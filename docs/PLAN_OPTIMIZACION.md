# Project Baseball Android — plan de optimización (2026-12-12)

Objetivo: **que el juego consuma menos (CPU, calor, batería) y se vea y juegue exactamente igual**, a 30 FPS fijos
(40 y 60 quitados: calientan demasiado). Teléfono de referencia: S22 Ultra (Snapdragon 8 Gen 1, Adreno 730).

## 1. Dónde estamos (medido en diciembre)

Partido, ajustes del usuario (x1,5, FXAA, sombras, público de cartón, 30 FPS):

| | Valor |
|---|---|
| FPS | 30,0 fijos, tirones visibles ~0,8 % |
| CPU | **~1,8 núcleos**; A710 a ~2 000-2 150 MHz |
| GPU | ~72-74 % a ~240 MHz (de 818): va sobrada a 30 FPS |
| Temperatura | CPU máx. ~69 °C |

Reparto de la CPU por hilo (`/proc`, % de un núcleo):

| Hilo | % | Qué hace |
|---|---|---|
| Display Engine | 53 | traduce ~1 150 dibujos por fotograma (`draw_v3k`) + código de dibujo del propio juego (24 %) |
| Thread-4 (hilo GPU) | 48 | graba Vulkan: copias de índices y uniformes, descriptores, driver Adreno (38 %) |
| Thread-2 (principal) | 25 | lógica del juego; mucho tiempo en `port_dormir_us` (sondeo de los mutex «Render») |
| 3× Kinematics Jobs | ~27 | animación; **~65 % de sus muestras en `sceKernelWaitSema`** (sondeo con espera 0) |
| 2× KineCore_MT | ~12 | animación; ~80 % de sus muestras en `syscall` |
| MainMultiTask, DataStream, audio | ~15 | trabajos sueltos, audio |

**Conclusión: la GPU no es el problema; el gasto está en la CPU, en tres bloques:**
1. Traducir dibujos (Display Engine).
2. Enviar a Vulkan (hilo GPU).
3. Hilos del juego que **se despiertan y se duermen miles de veces por segundo** sin trabajo útil.

## 2. Lo que ya está hecho (no repetir)

- **Esperas:** sondeos de semáforo y mutex que duermen; audio y limitador sin espera activa; Finish ligero (p45).
- **Por dibujo:**
  - índices en rango compacto (p10);
  - vértices sin copia intermedia (p14);
  - texturas estables comprobadas cada 8 fotogramas (p15);
  - **caché de vértices entre fotogramas (p21, 99,7 % de aciertos)**: «dejar de copiar vértices» ya está hecho en
    lo esencial;
  - superficies solo en la GPU (p20/p36).
- **Hilo GPU asíncrono (p23/p26/p28)**, Swappy, 10 escenas en vuelo, búferes de escena de 32 MB (p42/p46).
- **GPU:** sombras/RTT a x1 (p27), anisotrópico 4x (p30), profundidad DONT_CARE (p29), sin público por defecto
  (p13), cartón (p43).

**Probado sin ganancia:**
- shaders con `spirv-opt` (p49);
- UBO en vez de SSBO (p48);
- público reducido (p50);
- afinidad de hilos (dos veces);
- ADPF (el S22 no lo soporta);
- camino viejo de vértices;
- más escenas en vuelo;
- quitar `appCategory=game`.

> Corrección a lo que se dijo el 05-12: «dejar de copiar vértices con una extensión de Vulkan» ya no vale la
> pena, porque la caché p21 ya evita casi todas esas copias. Lo que se sigue copiando en cada dibujo son los
> **índices** y los **uniformes**.

## 3. El plan, por fases (de lo barato y seguro a lo grande)

Cada fase se mide igual (ver §4) y solo se queda si baja el consumo **sin** cambiar la imagen ni los 30 FPS.
Cada cambio lleva su variable para apagarlo (`PB_...=0`), como siempre.

### Fase 0 — Medir mejor (½ sesión, sin riesgo)

El perfilador por muestras exagera el peso de `syscall`/`nanosleep`. Antes de tocar nada, saber cuánto cuestan de
verdad las esperas.
- Añadir a `medir_android.py`, por hilo:
  - tiempo de usuario y de núcleo (`utime`/`stime` por separado);
  - **cambios de contexto por segundo** (`voluntary_ctxt_switches` / `nonvoluntary_ctxt_switches` de
    `/proc/<pid>/task/*/status`).
- Contadores en el port (en el log cada 5 s):
  - esperas de semáforo con espera 0 que fallan, por nombre de semáforo;
  - vueltas de `mutex_respiro`;
  - despertares del hilo GPU por la cola (`cq_publica` con `g_cq_w_espera`).
- Protocolo de medida: **desenchufado** (cargar suma calor), teléfono en reposo 10 min antes, A/B alterno
  A-B-A-B de 60 s.

Resultado esperado: una tabla de «despertares por segundo» por hilo. Si pasan de ~2 000/s en total, la fase 1 es
la más rentable.

### Fase 1 — Que los hilos duerman de verdad (1-2 sesiones, riesgo bajo)

Es lo que en MLB 2K12 dio +14 % y menos calor (un hilo que giraba en vacío). Aquí hay tres sospechosos:

1. **Semáforos sondeados** (`vita_hle_sceKernelWaitSema` con espera 0, `hle_kernel.c`). Kinematics, KineCore,
   MultiTask y DataStream preguntan sin parar y duermen 1-4 ms en cada fallo.
   - Cambio: tras N fallos seguidos, esperar en la variable de condición **hasta que alguien haga Signal**, con
     un tope de 8-16 ms. Sigue despertando al instante cuando hay trabajo; solo se quitan las vueltas en vacío.
   - Riesgo: un hilo que sondea varias colas a la vez tardaría más en ver otra. Probar menú, partido, guardado y
     multijugador.
2. **Mutex «Render 0/1»** que el hilo principal sondea (`mutex_respiro`: duerme 0,2 ms → hasta ~5 000
   despertares/s). Cambio: esperar en la condición del mutex hasta que se suelte, con un tope de 1-2 ms.
3. **Cola del hilo GPU** (`cq_publica`, `gpu_vk.c`): cada dibujo puede despertar al hilo GPU (~2 300 por
   fotograma). Cambio: despertarlo por lotes (cada 32-64 dibujos, al final de escena o si la cola está a medias).
   Sin pérdida de paralelismo: el hilo GPU va igual por detrás.

Ganancia esperada: **−0,1 a −0,3 núcleos** y, sobre todo, menos calor: núcleos que pueden dormir de verdad.

### Fase 2 — Compilar mejor (1 sesión + preparar `libjuego.so` otra vez, riesgo bajo)

1. `libmain.so` se compila hoy con `-O2` y **sin `-march`** (armv8-a genérico). Pasar a `-march=armv8.2-a`, como
   `libjuego.so`. Esto da **atómicas LSE**: mutex, Interlocked y la cola, más baratos entre núcleos. Probar
   `-O3` solo en `gxm.c` y `gpu_vk.c`.
2. **Ayudantes del recompilador en línea**: el código del juego llama a `libmain.so` para cada `neon_dp`,
   `neon_ldst`, `vfp_mrs_apsr` y `vita_dispatch` (salto indirecto). Cada llamada cruza de biblioteca (PLT): no se
   puede integrar ni optimizar.
   - Cambio: versiones `static inline` en una cabecera que el C generado incluya (`include/shim`). Para
     `vita_dispatch`, una caché del último destino en cada punto de salto.
   - Hay que regenerar `libjuego.so`: 25 min en el teléfono o rápido en el PC. La huella de `libjuego.txt` cambia
     sola con el versionCode.
   - Ganancia esperada: **−5 a −15 % de CPU en los hilos del juego** (principal, Kinematics, Display Engine en su
     parte de juego). Es lo más cercano a «cambiar el traductor» que de verdad ayuda.

### Fase 3 — Hilo GPU más ligero (2-3 sesiones, riesgo medio)

1. **Caché de índices**, igual que la de vértices: mismo puntero del juego + mismo hash ⇒ reutilizar los índices
   ya subidos. El estadio repite sus ~377 000 índices en cada escena; hoy se convierten, se copian a la cola y
   luego al búfer de índices: **dos copias de ~1,5 MB por escena**.
   - Usar **índices de 16 bits** cuando el dibujo tenga menos de 65 536 vértices: la mitad de bytes.
2. **Escribir directo en el búfer de la escena**: el Display Engine reserva sitio en el búfer de índices/uniformes
   de la escena y escribe allí. La cola lleva solo la referencia y no copia los datos.
3. **Descriptores**: medir aciertos de la caché de conjuntos de texturas (`g_texset`). Si fallan mucho, usar
   plantillas de actualización (`vkUpdateDescriptorSetWithTemplate`) o `VK_KHR_push_descriptor` si el Adreno lo
   tiene. Menos tiempo en el driver.

Ganancia esperada: hilo GPU de ~48 % a ~25-30 % de un núcleo.

### Fase 4 — No repetir lo que no cambia (varios días, riesgo alto, la de más premio)

El estadio son ~700 dibujos idénticos en cada fotograma (mismo programa, texturas, uniformes y vértices).
- Firma por dibujo: programa + texturas + hash de uniformes + puntero/hash de vértices e índices.
- Si coincide con el fotograma anterior, el Display Engine **se salta la traducción** y reenvía el registro ya
  preparado.
- Más adelante, grabar los tramos estables en búferes de comandos secundarios de Vulkan y reutilizarlos.
- Riesgos: objetos congelados si la firma no ve un cambio; uniformes que cambian cada fotograma (cámara). Hay que
  separar lo que depende de la cámara: probablemente sea un buffer de constantes común que sí cambia y que se
  enlaza aparte.
- Ganancia esperada: **−20 a −40 %** de Display Engine + hilo GPU.
- Se hace después de la fase 3, porque reutiliza su «escribir directo» y su caché de índices.

### Opcional, cambia la imagen (solo si el usuario lo quiere)

- Preajuste «Batería» en opciones = x1 + sin FXAA: GPU −20 %, A710 −12 % (medido el 05-12). El usuario prefirió
  x1,5 + FXAA; se deja como idea.
- Volver solo a ajustes más ligeros cuando Android avise de calor (`PowerManager.getCurrentThermalStatus`).

## 4. Cómo se mide cada fase

- `fuente/medir_android.py <nombre> 60 [VAR=valor]`, **A/B alterno** (A-B-A-B), teléfono desenchufado y en
  reposo antes.
- Se mira:
  - CPU en núcleos y por hilo;
  - despertares por segundo (fase 0);
  - MHz medios de A710/X2;
  - temperatura máxima de CPU;
  - FPS y tirones (`fuente/medir_tirones.py`, < 1 %).
- Imagen: capturas en las mismas tomas (`fuente/capturas_partido.py` + `hoja_capturas.py`) antes y después. Deben
  ser iguales.
- Jugabilidad: partido completo a mano, menú, guardar/cargar, volver desde otra app, multijugador.

## 5. Qué esperar en total

Si salen las fases 1-3, una estimación razonable es pasar de ~1,8 a **~1,3-1,4 núcleos** y unos **5-8 °C menos**
en la CPU, con la misma imagen. Con la fase 4, cerca de **~1,1**. Son estimaciones: cada fase se confirma midiendo
y se descarta si no gana, como se hizo con los shaders y el público.

Orden recomendado: **0 → 1 → 2 → 3 → 4**. Las fases 0-2 son baratas y seguras. La 3 prepara el terreno de la 4.

## 6. Resultados (2026-12-13)

Medido en el S22 con `medir_android.py`, que ahora también da por hilo el tiempo de usuario y de núcleo y los
cambios de contexto por segundo. Partido, 60 s, ajustes del usuario, teléfono enchufado al 99-100 % (casi sin
corriente de carga).

- **Fase 0** (`f0_base`):
  - CPU 1,76 núcleos; **~8 300 despertares por segundo**, pero el tiempo de núcleo del sistema es solo
    **0,26 núcleos (15 %)**.
  - Por hilo (usuario + núcleo): Display Engine 44 + 1 %, hilo GPU 34 + 5 % (solo 170 despertares/s), principal
    20 + 1 % (663/s), cada Kinematics ~7,6 + 0,6 % (439/s), KineCore ~4,2 + 0,6 % (457/s).
  - **El perfil por muestras engañaba**: los Kinematics no se van en `WaitSema`, hacen trabajo real.
  - La cola del hilo GPU no se despierta de más: la idea 3 de la fase 1 no hace falta.
- **Fase 1** (parche 52, `PB_SEMA_TOPE`):
  - con un tope de 16 ms en vez de 4, los despertares bajan un 17 % (8 188 → 6 821/s), pero **la CPU no cambia**
    (1,70 frente a 1,74 núcleos);
  - el parche se queda con 4 por defecto (como antes) y la variable sirve para pruebas;
  - la primera corrida con 16 falló antes del partido; la repetición fue bien (sin causa conocida).
- **Fase 2a** (`libmain.so` con `-march=armv8.2-a`):
  - A/B alterno de 5 corridas: con el cambio 1,75 y 1,77 núcleos; sin él 1,70, 1,71 y 1,79;
  - **sin ganancia**, revertido (en `CMakeLists.txt` queda el comentario).
- **Conclusión**: las esperas y las opciones de compilación ya no son donde está el gasto. Lo que queda es trabajo
  real de traducir y enviar dibujos (~0,85 núcleos entre Display Engine y el hilo GPU) y la lógica del juego. Las
  fases que pueden ganar algo son **la 3 (índices)** y **la 4 (reutilizar el estadio)**, que son de varias sesiones.
- Fase 2b (funciones auxiliares en línea): `vfp_cmp_f32`, `vfp_mrs_apsr`, `vita_dispatch`, `neon_dp` y
  `neon_ldst` son ~8-10 % de las muestras de los hilos del juego. Con lo visto en las fases 0-2a la ganancia real
  sería pequeña (~0,05 núcleos): queda detrás de la 3.
- Datos para la fase 3:
  - cada dibujo recorre sus índices 4-5 veces (mínimo/máximo, conversión, renumerado del camino crudo, copia a la
    cola, copia al búfer de Vulkan): ~22 millones de índices por segundo;
  - idea: caché de índices por puntero + hash, subidos una vez como 16 bits, con `vertexOffset` en vez de restar
    el mínimo a cada índice.

### Fase 3, caché de índices: hecha (2026-12-13, parche 53)
- Qué hace (`aplicar.py` p53, `gxm.c` + `gpu_vk.c`):
  - los índices del juego se suben una vez a un búfer propio de 16 MB (en 16 bits si el juego los tiene en 16; las
    tiras y abanicos ya convertidos a lista), con su mínimo/máximo guardado;
  - el dibujo crudo usa `vertexOffset = -mínimo` y ya no se copian índices a la cola ni al búfer de Vulkan;
  - misma política que la caché de vértices: clave puntero + tamaño + tipo, huella, estable tras 8 iguales, dinámico
    tras 3 cambios; se vacía con la de vértices al empezar escena;
  - con índices en rango compacto ya no se recorre `g_vsrc` para mín/máx ni se renumera (era la identidad);
  - los caminos no crudos rellenan `g_idx`/`g_vsrc` igual que antes (`pb_ic_materializa`);
  - `PB_SIN_CACHE_INDICES=1` la quita.
- Medido en el S22 (60 s de partido, A/B alterno):

  | | CPU total | Display Engine | Thread-4 (GPU) |
  |---|---|---|---|
  | sin caché (x1, x3) | 1,77 · 1,78 | 47,7 · 47,8 % | 39,6 · 39,7 % |
  | con caché (a, b, c) | 1,74 · 1,72 · 1,79 | 43,9 · 44,5 · 45,4 % | 39,8 · 39,6 · 40,8 % |

  (la corrida x2 sin caché bajó a 26,9 FPS y no cuenta).
- Aciertos 99,5 % (3,5 M aciertos, 4 700 copias, 18 000 dinámicos); solo usa ~950 KB. La imagen sale igual.
- **Ganancia real pequeña**: el hilo Display Engine baja ~3 puntos (~0,03 núcleos), el total queda dentro del ruido.
  El hilo GPU no cambia. Se deja activada porque no empeora nada y quita trabajo.
- Corrección (2026-12-16): aquí se escribió que los "22 millones de índices por segundo" eran una exageración porque
  la caché ocupa <1 MB. Es falso: <1 MB son los índices **distintos**, que se repasan enteros en cada escena (~377 000
  por escena, 30-60 veces por segundo). El volumen era correcto; lo barato era cada pasada (bucles vectorizados).
- Riesgo conocido: un búfer estable solo se vuelve a comprobar cada 8 fotogramas (igual que los vértices), así que un
  cambio en el sitio puede verse hasta 8 fotogramas tarde.
- Lo que queda con premio de verdad es la **fase 4** (no repetir los dibujos del estadio que no cambian).

### Fase 4: medida antes de hacerla, y cambiada por el parche 54 (2026-12-16)
- **¿Cuánto se repite?** Diagnóstico temporal en `draw_v3k`, comparando cada dibujo con el mismo de 1-3 fotogramas antes
  (90-92 % emparejados, vista de bateo):
  - uniformes de vértice iguales: 71-82 %;
  - uniformes de fragmento + texturas + estado iguales: 20-32 %;
  - **todo igual: 12-22 %**. La idea de «~700 dibujos idénticos por fotograma» no se cumple: reenviar dibujos
    enteros daría poco. Aparcada.
- **Lo que sí gastaba**: el ~20 % de los dibujos iba por el camino viejo (cada vértice a vec4 float): 15-20 us por dibujo
  frente a ~0,3 us, unos 100 de los 119 ms/s de «preparación+vértices». Motivos: U8x3 sin normalizar (el Adreno 730
  no lo lee, tampoco x4) y registros desalineados (F16x4 + U8x3 = 11 bytes).
- **Parche 54** (`aplicar.py`, `gxm.c`): esos vértices se reempaquetan una vez a un registro alineado (U8/S8 a F16, exacto;
  otros a 4 componentes con w = 1 o a F32) y siguen por el camino crudo y la caché de vértices. 32 MB de tope
  (usa ~1,2 MB). `PB_SIN_REEMPAQUE=1` lo quita. Como las otras cachés, lo estable se comprueba cada 8 fotogramas.
- Camino viejo: de ~20 % de los dibujos a **0** en el partido; «preparación+vértices» de 119 a 16-21 ms/s; vértices
  máximos por escena de ~7,2 a ~4,0 MB.
- A/B alterno en el S22 (60 s, teléfono a 40 °C de batería, por USB):

  | | CPU total (núcleos) | Display Engine | Thread-4 (GPU) |
  |---|---|---|---|
  | sin (x1, x2, x3) | 1,81 · 1,69 · 1,81 | 44,5 · 42,4 · 44,7 % | 40,8 · 38,4 · 40,5 % |
  | con (a, b, c) | 1,74 · 1,70 · 1,73 | 35,2 · 34,0 · 34,8 % | 40,0 · 39,1 · 39,8 % |

  **Display Engine −21 %** (claro en las tres parejas). CPU total 1,77 -> 1,72 de media: solo −3 % y con solape entre
  corridas. El hilo GPU no cambia.
- Imagen: 36 capturas por lado (`pruebas/cap_p54_pares0.jpg` y `1`), sin diferencias a la vista. Solo un estadio (AT&T
  Park) y vista de bateo: falta probar a mano otros estadios, jugadas en defensa, repeticiones y partido completo.
- Siguiente candidato: el **hilo GPU** (~40 % de un núcleo), que ninguna fase ha bajado todavía. Los ms/s de «envío» del
  log (órdenes ~80, asignar ~37, descriptores ~32, texturas ~27) dicen por dónde empezar.

### Hilo GPU: parches 55 y 56 (2026-12-16)
- Perfil (`pruebas/perfil_g1.txt`, hilo Thread-4): driver Adreno 35 %, libc 39 % (copias, esperas y llamadas al sistema),
  port 23 %. `texset_busca` sola (huella byte a byte de 384 bytes por dibujo) ~8 %.
- **Parche 55**: conjuntos de 16 texturas permanentes entre escenas (98 % reutilizados; se vacían cuando se destruye una
  textura o se llenan los 8192), huellas de 8 en 8 bytes, y la cola vuelve al principio cuando se vacía.
  Quitar: `PB_SIN_SETS_FIJOS=1`, `PB_COLA_SIN_REINICIO=1`.
- **Parche 56**: si un dibujo repite estado, texturas, uniformes y formato de vértices del anterior, se encola una orden corta
  (`CQ_REPITE`) y el hilo GPU solo enlaza vértices y dibuja. ~20 % de los dibujos, 0 perdidos. Quitar: `PB_SIN_REPITE=1`.
- A/B alterno en el S22 (`apk_p54` frente a `apk_p56`, 60 s, batería 40-42 °C):

  | | CPU total (núcleos) | Thread-4 (GPU) | Display Engine |
  |---|---|---|---|
  | p54 (a, b, c) | 1,69 · 1,61 · 1,79 | 40,0 · 38,1 · 38,7 % | 34,7 · 33,2 · 33,8 % |
  | p56 (a, b, c) | 1,62 · 1,60 · 1,56 | 31,6 · 30,8 · 30,5 % | 34,3 · 34,5 · 33,1 % |

  **Hilo GPU −20 %** (claro en las tres parejas). CPU total 1,70 -> 1,59 de media (−6 %), con mucha dispersión. La
  temperatura no mejora de forma medible en corridas de 60 s.
- Imagen: 33 capturas (`pruebas/cap_p56_pares0.jpg` y `1`), sin fallos a la vista. Solo AT&T Park y bateo.

### Repos consultados a petición del usuario (2026-12-16)
- [mlb-15-recomp](https://github.com/kelvin-quida/mlb-15-recomp) (PS3 -> PC, D3D12). Sus mejoras: vértices leídos por la GPU y
  caché de geometría estática (ya las teníamos: crudo, p21, p53, p54), caché de descriptores (p55) y **juntar dibujos
  seguidos** (de ahí sale el p56). Su mayor salto es la animación en código nativo (Edge HLE), pero sustituye la imitación de los SPU;
  aquí el código ya es ARM. En nuestro perfil lo interpretado (`neon_dp`...) pesa 3-7 % del trabajo de Kinematics y solo es grande en
  KineCore (~9 % de un núcleo en total): ganancia posible ~0,03-0,05 núcleos. Queda detrás.
- [show20-pc](https://github.com/ChronoRixun/show20-pc) (PS4 -> PC, Vulkan): sus problemas son de recarga de texturas y de muchos
  cálculos de deformación en la GPU; no son los nuestros. No se ha copiado código de ninguno.

### Parche 57: fallo de imagen de las cachés de geometría (2026-12-17)
- El usuario vio en un partido «pantallazos»: texturas mal, cosas estiradas y recuadros que antes no salían.
- Causa: las cachés de índices (p53), vértices (p21) y reempaque (p54) daban un trozo por bueno tras 8 comprobaciones
  iguales y después solo lo volvían a mirar cada 8 fotogramas. Si el juego lo cambiaba entre medias, se dibujaba con datos
  viejos hasta 8 fotogramas. Medido con un diagnóstico (90 s): 62 dibujos con índices viejos y 37 con vértices viejos.
  El p54 lo empeoró al pasar por la caché mallas que antes se convertían en cada fotograma.
- Arreglo: cada trozo se comprueba una vez por fotograma; solo se ahorra si varios pases lo dibujan en el mismo fotograma.
- Coste (A/B 2+2, `apk_p56` frente a `apk_p57`): Display Engine 35,6 → 38,3/39,7 % (+3-4 puntos); hilo GPU y CPU total
  sin cambio apreciable (1,62/1,64 → 1,58/1,67 núcleos). Se pierde parte de lo ganado en la fase 3, a cambio de imagen correcta.
- Lección: con la memoria del juego no vale fiarse de que algo «estable» siga igual; hay que mirarlo cada fotograma
  (o vigilar las escrituras, que sería la mejora siguiente si hace falta recuperar ese coste).
- Pendiente: partido completo a mano para confirmar que los fallos han desaparecido.

### Plan cerrado (2026-12-19)
- Resultado final: CPU ~1,8 → ~1,6 núcleos a 30 FPS fijos; Display Engine 53 → ~39 %, hilo GPU 48 → ~31 %. Sin cambio de
  temperatura medible en pruebas cortas.
- El usuario da por terminado el trabajo de rendimiento. Lo que queda (detección de escrituras, funciones auxiliares en
  línea, animación nativa) son ~0,03-0,05 núcleos cada una. El usuario descarta bajar la calidad de imagen
  automáticamente con el calor.
- 2026-12-20: el usuario confirma jugando que el parche 57 quitó los fallos de imagen. Nada pendiente.

## 60 FPS reales: evaluación (2026-12-22)

Reabierto a petición del usuario. Banco: `fuente/medir60.py` (S22 Ultra cargando por USB, ficheros `pruebas/g60_*.txt`). Una
pasada por variante y no todas empezaron con la GPU igual de libre: las diferencias pequeñas no son concluyentes.

| Prueba (60 s de partido salvo la última) | FPS medio | FPS mín. | Muestras con GPU recortada | Piel al final |
|---|---|---|---|---|
| v0.2.0, x1,5 + FXAA (`s60a`) | 57,4 | 48,5 | 40 % | 41,4 °C |
| sin modo sostenido (`s60c_sost0`) | 53,7 | 48,0 | 67 % | 41,7 °C |
| x1 + FXAA (`s60c_x1`) | 55,7 | 51,3 | 67 % | 41,5 °C |
| x1 sin FXAA (`s60c_x1nofx`) | 59,6 | 58,1 | 25 % | 41,9 °C |
| sin marca de juego, x1,5 + FXAA (`s60d_nojuego`) | 52,1 | 41,1 | 67 % | 41,7 °C |
| **x1 sin FXAA, 7 minutos (`s60d_largo`)** | **56,3** | **49,7** | 44 % | **44,0 °C** |

- **60 fijos no se sostienen hoy**, ni a x1 sin FXAA: aguanta ~1 minuto a 58-60 y luego oscila entre 50 y 60.
- El freno es el recorte de reloj del teléfono (GPU a 285 de 818 MHz, A710 1555, X2 1843, y más bajo con la piel a 43 °C).
  Quitar el modo sostenido o la marca de juego (GOS) no lo evitó: no hay indicio de que sean la causa.
- Presupuesto aproximado (MHz x ocupación): a 285 MHz caben 4,75 M de ciclos por fotograma a 60. Gasto: ~5,7 M a x1,5 + FXAA
  y ~4,6 M a x1 sin FXAA. Con margen hay que bajar a ~4,0 M: ~13 % menos que x1 sin FXAA o ~30 % menos que lo actual.
- Sin probar: aligerar el estadio (lo que más pesa), medir y recortar el pase final (con FXAA apagado sigue haciendo la primera
  pasada), objetivo de ADPF para 60 (sigue en 25 ms), sin cargar por USB, restricción de potencia KGSL, controlador Turnip.
  Las dos últimas no quitan calor.

### Parche 58: FPS máximos y menos GPU en el pase final (2026-12-22)

El usuario cambia el objetivo: FPS lo más altos posible, no hace falta que sean fijos, siempre por encima de 30.

- **Opción nueva** «Fotogramas por segundo: 30 / Máximos (hasta 60)» en la pantalla de opciones (`[android] fps=60`). Por defecto 30.
- **Escalado directo a la ventana**: sin textura intermedia ni copia; Catmull-Rom de 5 lecturas y colores en media precisión; sin
  FXAA su pase no se hace. Pase final a x1,5 + FXAA: ~2,4 -> ~1,8 ms. `PB_PP_DIRECTO=0` = camino anterior.
- **Profundidad D24S8** en vez de D32S8: mapa de sombras ~75 -> ~56 ms/s. `PB_DS24=0` = anterior.
- **Escena repetida vacía** (720x408, 0 dibujos) sin enviar. Ahorro de GPU inapreciable.
- A/B corto a x1,5 + FXAA (45 s, una pasada): 5,77 -> 5,2-5,3 M de ciclos por fotograma (~9 %).

| Prueba larga con el parche 58 | FPS medio | Lo normal en caliente | Mínimo (5 s) | Piel al final |
|---|---|---|---|---|
| x1,5 + FXAA, 5 min | 52,5 | 45-58 | 35 (un solo tramo, el último; el resto >= 44) | 44,2 °C |
| x1 sin FXAA, 7 min | 53,2 | 44-60 | 43 | 45,9 °C (batería 42,2) |

- **En partidos largos el parche 58 no demuestra más FPS**: a x1 sin FXAA antes dio 56,3. No son comparables del todo (esta segunda
  prueba salió con la batería a 37,5 °C en vez de 36,3), pero manda el calor, no el pase final.
- **Descartado, medido**: pantalla a 120 Hz (54 FPS, más recorte; una pasada). Shaders limpios (`fuente/limpia_spv.py`: lecturas
  alineadas, índices constantes, sin pares pack/unpack F16; 333 000 -> 106 000 instrucciones en 190 shaders): escena principal
  8,0-8,4 ms, igual que antes. El compilador del Adreno ya lo quitaba.
- Cuidado con `medir60.py`: dos pruebas solapadas guardan como «original» el ini de la otra (dejó hz=120). No encolarlas a ciegas.

### Estadio ligero: probado y descartado (2026-12-22)

Regla acordada con el usuario: si no baja un 20 % el trabajo de la GPU sin verse feo, se descarta y se cierra el rendimiento.
Prueba a x1,5 + FXAA, un partido (AT&T Park, vista de bateo), alternando la variante en cada fotograma (el calor afecta a todas por
igual), 17 tramos de 5 s. Tamaño = caja de la pieza proyectada en pantalla, piezas con `Lightmap0`.

| Variante | Dibujos quitados | Índices quitados | Escena principal |
|---|---|---|---|
| normal | 0 de 755 | 0 de 147 000 | 8,3-8,9 ms (lo habitual) |
| sin piezas < 2 % del alto | 11 | 186 | -0,4 % (ruido) |
| < 4 % | 36 | 1 338 | -1 % |
| < 8 % | 94 | 3 810 | -4 % |
| sin estadio (tope) | 755 | 147 072 | -27 % |

- Casi todo el peso está en piezas grandes, que no se pueden quitar sin dejar huecos. En el total de la GPU por fotograma
  (escenas + pase final) son ~3 % con < 8 % y ~19-20 % quitando el estadio ENTERO.
- El ~40 % de diciembre (11,5 -> 6,8 ms) era de la escena principal, no del total, y comparando partidos distintos.
- Código de la prueba: `fuente/android/prueba_estadio_ligero.py` (no está en la app). **Rendimiento cerrado.**

### Controlador Turnip: probado y descartado (2026-12-23)

A petición del usuario. Turnip v26.0.0 R8 (Mesa, compilado por terceros: `K11MCH1/AdrenoToolsDrivers`) cargado dentro de la app con
libadrenotools, sin root. Regla acordada: si no baja al menos un 15 % el gasto de GPU, o se ve mal, se quita.
S22 Ultra, misma APK, x1,5 + FXAA, partido de 40 s, piel a ~36 °C al arrancar, una pasada por modo y dos de fábrica.

| Controlador | FPS medio | FPS mín. | Ciclos GPU/fotograma | Muestras con GPU recortada |
|---|---|---|---|---|
| de fábrica (primera) | 57,2 | 42,2 | 6,09 M | 31 % |
| Turnip, automático | 52,7 | 45,4 | 9,73 M (+59 %) | 61 % |
| Turnip, `TU_DEBUG=gmem` | 51,5 | 43,1 | 10,58 M (+73 %) | 60 % |
| Turnip, `TU_DEBUG=sysmem` | 44,8 | 34,6 | 7,71 M (+26 %) | 67 % |
| de fábrica (última) | 56,8 | 44,7 | 6,15 M | 49 % |

- Arranca, llega al partido y la imagen se ve bien (vista de bateo, AT&T Park), pero gasta más GPU en todos los modos: **descartado**.
- Solo dice algo del Adreno 730 y de esta versión de Turnip; en otros teléfonos no se ha probado.
- Quitado del código y del teléfono. Medidas y cambio (`cambio.patch`) en `pruebas/turnip/`. Al quitar una carpeta de CMake hay que
  borrar también `app/app/.cxx/Release/<hash>`: si no, Gradle falla con CXX1409.
- **Rendimiento cerrado.**
