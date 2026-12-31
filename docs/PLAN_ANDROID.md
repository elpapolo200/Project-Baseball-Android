# Project Baseball para Android — plan (2026-11-08)

Carpeta aparte del port de PC: `<carpeta del proyecto>`. El PC
(`VitaRE\mlb15\recomp`, `MLB15_Port`, distribuible y repo) no se toca desde aquí.

Teléfono de pruebas: **Samsung Galaxy S22 Ultra** (Snapdragon 8 Gen 1, Adreno 730, 12 GB). Por ahora
sin cable al PC: las pruebas se hacen pasando el APK y leyendo `prueba.txt`/`log.txt` que la app
escribe en su carpeta (`Android/data/com.projectbaseball.app/files`). Sin emuladores.

## Carpetas

| Carpeta | Qué |
|---|---|
| `herramientas\` | Java 17 (Temurin), Android SDK 34, build-tools 34, NDK 27.2.12479018, CMake 3.22.1, Gradle 8.7, código de SDL2 2.32.10 (~3,6 GB). Licencia del SDK aceptada por el usuario (2026-11-08) |
| `app\` | proyecto Gradle (plantilla de SDL2): `app\jni\SDL` (SDL2), `app\jni\src` (nuestro código nativo) |
| `fuente\` | pruebas y, más adelante, la copia del port adaptada |
| `apk\` | APK listos para pasar al teléfono |
| `docs\` | este plan |

Compilar el APK:

```powershell
$H='<carpeta del proyecto>\herramientas'
$env:JAVA_HOME="$H\jdk17"; $env:ANDROID_HOME="$H\sdk"; $env:GRADLE_USER_HOME="$H\gradle_home"
cd <carpeta del proyecto>\app
& "$H\gradle-8.7\bin\gradle.bat" assembleDebug --no-daemon
# -> app\app\build\outputs\apk\debug\app-debug.apk
```

## Por qué recompilación (y no ejecutar el código de la Vita)

La Vita es ARMv7 (32 bits, Thumb-2). El Snapdragon 8 Gen 1 y casi todos los móviles nuevos **ya no
ejecutan código de 32 bits**. Así que, igual que en PC, armrecomp traduce el juego a C y se compila,
ahora para ARM64 (`aarch64-linux-android`). Comprobado el 2026-11-08: una muestra de 300 funciones
traducidas compila para ARM64 **sin errores** con el clang/LLVM 19 que ya reparte el launcher.

## Sin nada del juego

Igual que en PC: `libjuego.so` se genera a partir de la copia del jugador.
1. Primera versión: el **launcher de PC** genera `libjuego.so` para Android (botón «Crear versión
   para Android»; clang + ld.lld con objetivo ARM64, ya incluidos en LLVM 19) y el jugador la copia
   al móvil junto con la carpeta `PCSA00511`.
2. Más adelante (opcional): compilar en el propio teléfono.

El APK solo lleva el port (como el exe en PC).

## Estado (2026-11-08)

- [x] Herramientas instaladas.
- [x] Código del juego traducido compila para ARM64 (muestra).
- [x] APK de prueba (`apk\ProjectBaseball-prueba-vulkan.apk`): SDL2 + Vulkan a pantalla completa, color
      cambiante, toques en pantalla, FPS y formatos de la GPU en `prueba.txt`. Compila; **sin probar en
      el teléfono**.
- [x] Inventario: de 49 fuentes (port + runtime), 17 compilan ya con el NDK; 31 solo fallan por
      `windows.h` (y `shc.c` por glslang). Lo pesado (gráficos `gxm.c`/`gpu_vk.c`, shaders v3k, audio
      `hle_ngs.c`, texturas, runtime) apenas usa Windows.
- [x] **Capa de compatibilidad** `fuente\android\include\windows.h` + `fuente\android\compat_win.c`
      (secciones críticas recursivas, variables de condición con reloj monotónico, hilos, eventos,
      semáforos, temporizador de alta resolución, relojes, atómicos, archivos con '\' → '/', búsqueda
      con comodines, `.ini` como GetPrivateProfileString, UTF-8↔UTF-16, `dlopen`, stubs GDI para la
      ventana de reserva de `hle_display.c`; `GetWriteWatch` devuelve fallo y el port no la usa).
      `fuente\android\pre\gxm_pre.h` se incluye antes de `gxm.c` (funciones usadas antes de declararse).
- [x] **40 de 43 fuentes compilan para ARM64** (`fuente\probar_ndk.ps1`): gráficos, Vulkan, kernel,
      audio, archivos, `.arc`, texturas, mando/teclado, runtime de vitarecomp. Faltan, por diseño, los
      3 de interfaz Win32: `launcher.c`, `hle_savedialog.c` (lista de partidas) y `hle_dialog.c`
      (teclado del nombre). Fuera de Android: `ui_estilo.c`, `opciones.c`, `texturas_hd.c`,
      `recompilar.c`, `watchdog.c`, `vk_comprobar.c`, `shc.c`.
- Copia de los fuentes del PC: `fuente\sincronizar_desde_pc.ps1` (sobrescribe `fuente\port`, nunca
  `fuente\android`).

## Hecho el 2026-11-08 (tarde)

- El usuario probó el APK de colores en el S22: **Vulkan + SDL2 funcionan**.
- `fuente\android\dialogos_android.c` (diálogos sin ventanas), `launcher_android.c` (carpeta pública
  `/storage/emulated/0/ProjectBaseball`: `PCSA00511/`, `eboot.elf`, `libjuego.so`, `.ini`, `datos/`;
  libjuego.so se copia a la memoria interna antes de `dlopen`; avisos con SDL_ShowSimpleMessageBox),
  `shc_android.c` (sin glslang: los shaders propios ya van en SPIR-V en `host/shaders/*.h`),
  `arranque_android.c` (SDL_main → `port_main`), `stubs_android.c` (watchdog/recompilación del PC).
- `compat_win.c`: `vulkan-1.dll` → `libvulkan.so`; la consulta de capacidades de la superficie se
  intercepta (preTransform IDENTITY + tamaño en horizontal: el S22 es vertical de fábrica, Android
  gira al componer); XInput no existe (mandos por SDL).
- Java: `ProjectBaseballActivity` (permiso «Acceso a todos los archivos», pantalla encendida) y
  `MandoEnPantalla` (botones en pantalla que mandan las teclas del port: X/C/Z/V, Q/E, Intro,
  Mayús. dcha., flechas, WASD; toques fuera de los botones = pantalla táctil de la Vita).
- **CMake con todo el port: `libmain.so` (2,4 MB) enlaza** (`-Wl,--no-dependent-libraries` por los
  `#pragma comment(lib)` del PC).
- `fuente\generar_libjuego.ps1`: armrecomp → split/fix (scripts de VitaRE\tools) → clang LLVM 19
  `aarch64-linux-android29 -march=armv8.2-a` → `ld.lld -shared` contra libmain.so (DT_NEEDED) con
  `fuente\android\libjuego.map` (solo exporta lo que pide juego_dll.c) y `juego_base_android.c`
  (TLS ELF, memoria en línea, memcpy). Salida en `fuente\salida\`.
- Instrucciones para el teléfono: `docs\LEEME_ANDROID.txt`.

- **Primer paquete completo para el teléfono** en `apk\`: `ProjectBaseball.apk` (2,6 MB),
  `ProjectBaseball\libjuego.so` (128 MB, 7 exportaciones, sus 552 importaciones existen en libmain.so)
  y `eboot.elf`. Sin probar en el teléfono. Arreglos de esta tanda: el port corre en un hilo de 16 MB de
  pila (como /STACK del exe), `-fvisibility=hidden` quitado del generador (ocultaba las entradas), dos
  importaciones por defecto (`_Xlength_error`/`_Xout_of_range`) en stubs_android.c.

## Primera prueba en el S22 (2026-11-09)

- **Menú perfecto (~38 FPS), al entrar al partido pantalla negra y se cierra**, sin ningún fallo en el
  log (se corta de golpe en `GAME_STATE_LINEUP_INTRO`, creando superficies del estadio). Memoria libre
  al arrancar: 273 MB. Dos causas:
  1. La swapchain se rehacía 1 433 veces: con preTransform IDENTITY Android devuelve `VK_SUBOPTIMAL_KHR`
     en cada acquire/present y el port lo trata como «rehacer». Ahora `compat_win.c` envuelve
     `vkGetDeviceProcAddr` → `vkAcquireNextImageKHR`/`vkQueuePresentKHR` y convierte SUBOPTIMAL en SUCCESS.
  2. Resolución interna x3 (la del PC): superficies del partido enormes → Android lo mata por memoria.
     `launcher_android.c`: `[video] resolucion` por defecto **1** en el móvil.
- Diagnóstico nuevo en `arranque.txt`: fallos con señal, PC y LR como `lib+desplazamiento`
  (`al_fallar`), y memoria del juego / libre del sistema cada vez que cambia >64 MB (`vigila_memoria`).
- Solo cambia el APK (libjuego.so sirve igual).

### Segunda prueba (2026-11-09)

- Swapchain arreglada (1 sola creación) y x1, menú a 60 FPS. Al entrar al partido sigue negro: el hilo de
  dibujo pasa ~907 ms/s en `vkCreateGraphicsPipelines` (Adreno ~7 ms por pipeline; en la NVIDIA ~0) y a
  2,3 FPS deja de presentar. Luego la memoria del juego baja (1149 → 141 MB) a la vez que la del sistema:
  compactación de app en segundo plano y cierre por Android.
- Medido en el PC a x1 con el guion del partido: GPU 550 MB dedicada + 436 compartida, RAM 1,37 GB
  (`scratchpad\gpumem.ps1`): la memoria de texturas no explica el cierre.
- Nuevo en `compat_win.c`: caché de pipelines en disco (`datos/shaders_cache.bin`, inyectada en
  `vkCreateGraphicsPipelines`, guardada cada 15 s si hay nuevas), contadores de pipelines/memoria Vulkan/
  esperas a la GPU/DEVICE_LOST. `launcher_android.c`: vigilante (8 s sin fotogramas → `ATASCO` en
  arranque.txt + pilas de todos los hilos en `datos/pilas.txt` con señal de tiempo real y
  `_Unwind_Backtrace`). `arranque_android.c`: siempre horizontal (`SDL_HINT_ORIENTATIONS`) y ciclo de vida
  (segundo plano, poca memoria) en arranque.txt.
- **Pantalla de opciones antes de jugar** (`OpcionesActivity.java`, es el icono): resolución x1-x3, FPS
  30/60, brillo, nitidez, FXAA, sombras, jugadores alta, mostrar FPS, botones en pantalla (mostrar, tamaño,
  opacidad: `[pantalla_tactil]`), comprobación de PCSA00511/eboot.elf/libjuego.so y el permiso.
  `Ini.java` lee/escribe ProjectBaseball.ini conservando el resto.

### Tercera prueba, por adb con cable (2026-11-09): ¡PARTIDO JUGABLE!

- adb: `herramientas\sdk\platform-toolsdb.exe` (en Git Bash con `MSYS_NO_PATHCONV=1` y rutas locales
  `C:/...`). Teléfono real: SM-S908U, Android 16, **7,2 GB** (modelo de 8 GB). Con PIN: hay que pedir al
  usuario que lo desbloquee. Capturas con `screencap` → `pruebas\`.
- `entorno.txt` en la carpeta del teléfono = variables de entorno del PC (p. ej. `MLB15_PAD_GUION` con
  `VitaRE	ools\guion_partido.txt` llega solo al partido). Quitarlo después de probar.
- El vigilante con `_Unwind_Backtrace` cerraba el juego (SIGILL por PAC en Android 16): ahora cadena de
  marcos x29 y 30 s de margen.
- **Causa real del cierre**: «GL mtrack» (memoria del driver) 0,8 → 3,9 GB al cargar el estadio y lmkd
  mataba el juego. Los shaders de v3k copian los uniformes al banco `sa` con un bucle de índice
  variable: Adreno manda las tablas de registros a memoria privada por hilo y por pipeline.
  `fuentendroid\parchesplicar.py` (lo llama `sincronizar_desde_pc.ps1`) desenrolla ese bucle y el
  de `outs`. Resultado: pico 1,15 GB, partido jugándose (BATTER_UP/IN_PLAY/PLAY_OVER) a ~22-25 FPS con
  límite 30. Mismo parche serviría en PC (no aplicado allí).
- Pantalla completa por defecto en el móvil (`pantalla_completa`=1): sin barras del sistema.

### Ronda de consumo 1 (2026-11-09), medida con `fuente\medir_android.py` (partido, 60 s)

| | CPU (núcleos) | GPU | FPS (límite 30) | pantalla |
|---|---|---|---|---|
| inicio | 1,95 | 63 % | 23 | 120 Hz |
| ronda 1 | 1,61 (mín. 1,51) | 58 % | 23,7 | 30 Hz |

Hecho: pantalla a la frecuencia del límite de FPS (`ProjectBaseballActivity.fijarFrecuencia`, `[android] hz`);
sondeos de semáforo/LwMutex que duermen en la variable de condición (el perfil tenía el 60 % de la CPU
en syscall/nanosleep/sched_yield); audio sin sondeo; limitador sin espera activa; QPC con `cntvct_el0`;
búferes de pantalla solo en la GPU (`PB_FB_MEMORIA=1` vuelve atrás); 8 escenas en vuelo con búferes de
16/4/4 MB; nombres de hilo de la Vita; perfilador propio `perfil_android.c` (`PB_PERFIL=inicio,dur`,
simpleperf necesita `security.perf_harden`, no se toca). Todo Android-only en `parches/aplicar.py`.
Probado: pase final y salida a 720p apenas cambian la GPU (5 puntos). Queda: el hilo «Display Engine»
(~75 % de un núcleo, ~35 ms de CPU por fotograma con ~55 escenas y ~1 150 dibujos) y la GPU (58 %).

### Ronda de consumo 2 (2026-11-09)

- (2026-11-09; cambiado el 2026-12-05: ver «Arranque directo al menú principal») La intro se dejaba como el original. Medido: los 22 s antes del menú son
  los 4 logos (4 s + fundidos cada uno, tabla 0x81F1592C, byte +8 = saltar, sub_81030B96); no se toca.
- Perfil del hilo de dibujo por biblioteca: port 47 %, memcpy 21 %, driver Adreno 15 %, juego 15 %.
- Hecho: do_draw con índices en rango compacto sin tabla de sellos (parche 10; ~23 -> 24,7 FPS);
  `PB_SOLO_GPU=dir,...` para probar superficies que no vuelvan a memoria (0xA4E8A160 se ve bien, sin
  ganancia clara, apagado); `[android] nucleos` / `PB_NUCLEOS` (afinidad; sin X2 no ayuda: Android ya
  pone el hilo de dibujo en los A710); `appCategory=game`/`isGame` (Game Booster de Samsung); modo
  sostenido pedido (`[android] sostenido`) pero el S22 dice «no disponible».
- `medir_android.py` ahora da MHz medios por grupo (A510/A710/X2), temperatura máxima de CPU/GPU y en
  qué núcleos corre cada hilo. OJO: tras muchas pruebas seguidas el teléfono ya está caliente (CPU
  72-82 °C) y baja frecuencias: comparar solo pruebas hechas en las mismas condiciones.
- Límite 24 o 30 FPS dan lo mismo (22,7): el ritmo lo marca la ida y vuelta hilo principal <-> hilo de
  dibujo (se esperan uno al otro). Siguiente palanca: que el hilo de dibujo haga menos por dibujo
  (draw_v3k, copias de vértices, hash de texturas por escena) o paralelizar la traducción.

### Opción 2: qué dibuja el juego (2026-11-09)

`PB_RESUMEN=<fotograma>` (parche 12) lista las escenas de un fotograma. Partido (fotograma ~6700): 7
escenas. La principal (720x408) tiene 1 144 dibujos / 377 000 índices: estadio ~700 dibujos pequeños
(Texture0+Lightmap0+StadiumCastShadowsTexture, 3 programas), jugadores ~100, 112 sprites diminutos,
público 47 figuras (CrowdSpriteTextureSampler). Antes: atlas del público 256x256 con ~40 espectadores 3D
con esqueleto (70 000 índices) y su composición 512x1024, mapa de sombras (37 dibujos) y la escena
960x544 de sombras del montículo (33).
- **Sin público por defecto** (parche 13, `[android] publico=1` o el interruptor de la pantalla de
  opciones lo devuelve): FPS 24,7 -> 26,8-28, GPU 60 -> 55 %, A710 1 834 -> ~1 600 MHz.
- Siguiente: el estadio son ~700 dibujos casi iguales cada fotograma: guardar entre fotogramas lo ya
  traducido (vértices/índices) de los que no cambian.

### Menos trabajo por dibujo (2026-11-09)

- Parche 14: vértices contiguos sin la copia intermedia a g_cbuf (se copiaban dos veces): preparación
  140 -> 100 ms/s, FPS 28 -> 29,7.
- Parche 15: texturas estables (60 comprobaciones sin cambios) solo se comprueban cada 8 fotogramas:
  «texturas» 90 -> 44 ms/s, FPS -> 30,9 (límite 60). Con límite 30: ~27-30 FPS, CPU máx. 70 °C,
  A710 1 555 MHz.
- Ahora la espera dominante es «contexto» (~170 ms/s): la GPU empieza a ser el límite.

### 30 FPS estables (2026-11-09)

- Medición nueva: frecuencia de la GPU (`/sys/class/kgsl/kgsl-3d0/clock_mhz`, iba a ~220 de 818 MHz) y
  fotogramas lentos (`[lentos]`, parche 16).
- Causa de no llegar a 30: el hilo de dibujo esperaba a la GPU. Con 8 en vuelo eran esperas de
  «contexto» (~160 ms/s); con más contextos pasaban a esperas de «textura»: los cubemaps de luz de los
  jugadores (8x8x6, `CubeGloss`) los pinta la GPU dentro de una superficie de 64x512 y la escena
  principal los lee en el mismo fotograma (`PB_OVERLAP_TRAZA=1`, parche 18).
- Parche 17: pend_overlap con el tamaño real de la textura (antes ancho x alto x 8).
- Parche 19: si esa textura ya existe y su superficie sigue en la GPU, se usa la del fotograma anterior
  (`PB_ESPERA_TEXTURAS=1` vuelve atrás).
- Parche 8: NCTX 16, 10 en vuelo por defecto (cada contexto ~200 MB entre búferes y descriptores; 16 =
  4,9 GB de PSS, 10 = 3,6 GB, 8 = 3,1 GB pero 28,3 FPS).
- Resultado con límite 30: 29,7 FPS de media, mínimo de 5 s 29,1, sin esperas de textura.

### 30 FPS fijos y más recortes (2026-11-09, tarde)

- 30 FPS fijos en Android: sin opción en OpcionesActivity, `launcher_ini_int("video","fps_max")` devuelve
  30 y la pantalla va a 30 Hz.
- Parche 20: superficies de >=128x128 servidas desde la GPU y nunca leídas por memoria no vuelven a
  memoria. Parche 21: caché de vértices (64 MB, 99,7 % de aciertos, 5,6 MB usados). memcpy del hilo de
  dibujo 16 % -> 5,5 %.
- ADPF (`adpf_android.c`, parche 22): el S22 responde «PowerHintSessions are not supported»; se queda
  para otros móviles. Quitar `appCategory=game` no cambia la GPU (se deja puesto).
- Estado: ~29,5 FPS de media, pero 20-40 % de fotogramas de 36-50 ms (tirones). Medido con el teléfono
  muy caliente tras horas de pruebas (batería 43-44 °C): repetir en frío. La GPU va a ~220-240 MHz.
- Ideas siguientes: repartir la traducción de dibujos en dos hilos (más estable, algo más de consumo),
  menos llamadas a Vulkan por dibujo (descriptores/binds repetidos), ritmo de fotogramas más suave.

### Hilo GPU y vsync (2026-11-09, noche)

- Parche 23: hilo «GPU Hilo» que graba Vulkan desde una cola (dibujos con copia de sus datos; empezar y
  terminar escena y presentar vacían la cola). Parche 26 (asíncrono del todo) se BLOQUEABA al arrancar:
  desactivado por defecto (`PB_GPU_ASINCRONO=1` para depurarlo). Volcado de pilas a petición: crear
  `datos/volcar` (vigilante).
- Vsync: `compat_win.c` deja solo FIFO y la cadena en el mínimo del driver (4 imágenes); el limitador del
  port va a 32 como red. Con FIFO la cuenta de `[lentos]` (intervalos en la CPU) ya no mide lo que se ve.
- Trazador de fotogramas lentos (parche 25, `[lento]`): en el partido el hilo de dibujo gasta 25-40 ms de
  CPU en los fotogramas lentos; el principal ~9 y el hilo GPU ~15.
- Probado sin resultado: afinidad por papel (`nucleos_criticos/resto`), prioridad -10 de los críticos,
  ADPF (no soportado en el S22), quitar `appCategory=game`.
- Medido al final: 30,0 FPS de media, mínimo de 5 s 29,8, con 150 presentaciones cada 5 s.

### x2 más ligero (2026-11-09)

- Parche 27: la resolución interna solo se aplica a los búferes de pantalla (`pb_res_para`, por
  superficie: `Target.pb_res`, scissor, viewport, sesgo, `gpu_res_scale`); sombras, máscaras y RTT van a
  x1 (`PB_RES_TODAS=1` lo quita). x2: GPU 374 -> 296 MHz con la misma imagen, memoria 4,0 -> 3,7 GB.
- A x2 el FXAA se apaga solo (launcher_ini_int de `suavizado`): GPU 76 -> 69 %.
- Opciones del móvil: solo x1 / x2 (x3 fuera; `resolucion` se limita a 2).
- x1 sigue siendo lo recomendado: GPU ~220 MHz frente a ~285 a x2.

### 30 FPS ESTABLES (2026-11-09, noche)

- El bloqueo del hilo GPU asíncrono: gpu_scene_begin toma g_cs y lo suelta gpu_scene_end (toda la
  escena); con el hilo GPU empezando la escena, gpu_module (shader nuevo a mitad de escena en el hilo de
  dibujo) esperaba g_cs para siempre. Parche 28: gpu_module con candado propio. Asíncrono activado por
  defecto (parche 26, `PB_GPU_ASINCRONO=0` lo quita). Hilo de dibujo 17-23 ms por fotograma, sin esperas.
- Medida buena = compositor: `dumpsys SurfaceFlinger --timestats -enable -clear` / `-dump` (histograma
  present2present de la capa SurfaceView). Partido, 40 s:
  - **x1: 1 203 fotogramas, los 1 203 a 33 ms (30,3 FPS) — 30 estables.**
  - x2: 1 194 fotogramas, 1 185 a 33 ms, 8 a 66 ms, 1 a 102 ms.
- Retraso de presentación (desired2present) 40-110 ms con FIFO y 4 imágenes: vigilar si se nota al batear.

### Retraso de botones, guardado (2026-11-09, noche)

- **Swappy** (Android Frame Pacing 2.1.3, Maven `androidx.games:games-frame-pacing`, Prefab,
  `swappy_static`; obliga a `c++_shared` y `android.useAndroidX=true`). Ganchos en `compat_win.c`:
  vkCreateDevice (añade VK_GOOGLE_display_timing; pedir las extensiones en dos pasos, una venía vacía y
  daba -7), vkGetDeviceQueue, vkCreateSwapchainKHR (init + 33,3 ms + sin auto-intervalo ni auto-pipeline;
  con auto bajaba a 24 Hz), vkQueuePresentKHR -> SwappyVk_queuePresent, vkDestroySwapchainKHR.
  `[android] swappy=0` lo quita. Medido x1, 40 s: 1 232 fotogramas, 1 230 a 33 ms, 2 a 66 ms; retraso
  (desired2present) ~15 ms (antes 40-110 ms con FIFO). `fuente/medir_pantalla.sh` mide esto.
- Guardado: la ruta salía doble (GetModuleFileNameA con «/»; vfs recorta por «\»): ahora `dir\ProjectBaseball`
  y al arrancar se mueven las partidas de ProjectBaseball/ProjectBaseball/datos a datos. Lista táctil de
  partidas: `ProjectBaseballActivity.elegirPartida` (AlertDialog) llamada por JNI desde
  dialogos_android.c (título, subtítulo y fecha de cada ranura; cancelar). Sin probar a mano.

### x2 más estable (2026-11-09/10)

- Medido en el compositor, 120 s de partido a x2: de 56 fotogramas perdidos (66 ms) a 21-39 según la
  prueba. Todavía NO es estable. El teléfono estuvo caliente (batería 38-42 °C, `thermal_pwrlevel` 10 =
  GPU limitada a 285 MHz buena parte del tiempo).
- Parche 29: profundidad/stencil con storeOp DONT_CARE si nadie la carga ni la muestrea (GPU 76 -> 74 %).
  Parche 30: anisotrópico 4x en vez de 16x (`PB_ANISO`): trabajo de GPU -17 % a x2. Parche 31: pase final
  bilineal ampliando <1,5x (sin ganancia medible).
- La GPU va al ~66 % de media: los fotogramas perdidos son picos, no falta de potencia media. En
  `pruebas\log_lim_def.txt` (traza `[lento]` ampliada a >44 ms, hasta 600): picos del hilo GPU (25-40 ms
  de CPU, el hilo de dibujo espera la cola; sospecha: pipelines nuevas al cambiar de cámara), esperas en
  `sceGxmFinish` (185 llamadas en 2 min, 3,1 s, peor 39 ms) y algún pico del hilo principal (50 ms).
- Sin efecto: `MLB15_FPS=40` (limitador), `MLB15_NITIDEZ=0`, `MLB15_POSPROCESO=0` (-8 puntos de GPU pero
  quita brillo/nitidez). `pruebas\compilar_instalar.ps1` compila e instala.

### Mando en pantalla nuevo (2026-11-10)

- `MandoEnPantalla.java` rehecho: faltaba la palanca DERECHA (la Vita tiene dos). Ahora: cruceta de una
  pieza (deslizable, diagonales), △○✕□ dibujados (no texto) con rodar de uno a otro, L/R, START/SELECT
  abajo en el centro, dos palancas semiflotantes, animación al pulsar, vibración
  (`[pantalla_tactil] vibracion=0` la quita) y atenuado a los 3,5 s sin tocar.
- Palancas analógicas: `nativoStick` (stubs_android.c, `pb_tactil_eje`) + parche 32 en input.c; sin la
  función nativa caen a W/A/S/D e I/J/K/L. START/SELECT en las esquinas de abajo (en el centro tapaban las pestañas GAME MODES/OPTIONS del menú).
  Probado por adb con toques simulados (capturas en `pruebas\mando*.png`): START entra al menú, la palanca
  izquierda mueve la selección, ✕ y la palanca se iluminan al pulsar. Sin probar: la palanca derecha
  dentro del juego, varios dedos a la vez y un partido.

### Ampliar la imagen (2026-11-10)

- El juego es 960x544 (1,76) y la pantalla del S22 Ultra 2316x1080 (2,14): a toda la altura quedan ~205 px
  negros a cada lado. Parche 33: `[video] zoom` (100-125 %, `PB_ZOOM`, deslizador «Ampliar imagen» en
  opciones) amplía sin estirar y recorta arriba y abajo. Medido en el menú (`pruebas\zoom_comparacion.png`):
  al 106 % ya corta media línea del título MAIN MENU y parte de las pestañas; al 112 % las corta casi
  enteras. Se deja en 100 % por defecto.
- El toque se traduce ahora sobre el rectángulo real de la imagen (`gpu_ventana_a_panel`; antes sobre toda
  la pantalla, desviado por las franjas). Sin confirmar: un toque simulado sobre la pestaña OPTIONS no hizo
  nada ni antes ni después (puede que esa pestaña no sea táctil).
- Para llenar la pantalla de verdad haría falta panorámico real: dibujar el 3D más ancho (proyección y
  superficie 720x408 del juego) dejando el HUD en 16:9. Sin empezar.

### Temperatura en pantalla (2026-11-10)

- `TemperaturaEnPantalla.java`: temperatura de la batería (ACTION_BATTERY_CHANGED, leída cada 2 s) bajo los
  FPS; amarillo desde 40 °C o estado térmico «moderado» de Android, rojo desde 44 °C o «grave».
  `[video] mostrar_temp` (1 por defecto) e interruptor «Mostrar temperatura del teléfono» en opciones.
  Probado: marca 39,5 con `dumpsys battery` en 39,6. Los sensores de CPU/GPU no son legibles para una app.

### Puntería del lanzamiento «a saltos» (2026-11-11, cambio hecho, falta probar lanzando)

- Queja: al apuntar el lanzamiento con la palanca izquierda solo hay unas 3 posiciones fijas.
- Descartado el mando: `PB_PALANCA_TRAZA=1` (parche 34, línea `[palanca]` en log.txt) con un empuje gradual
  simulado da 137, 164, 191, 215 en X y 86 en Y: el port entrega al juego la palanca analógica completa
  (la función nativa se usa; no cae a teclas).
- Descartado también: `vcvt` de punto fijo de VFP sin traducir (no aparece ninguno en `pseudo\eboot.asm`).
- En PC con mando la puntería va suave (lo confirma el usuario), así que no es la traducción del juego.
  Causa probable: la palanca en pantalla llegaba a tope con ~108 px (~7 mm de pulgar) y sin curva. Cambiado
  en `MandoEnPantalla.muevePalanca`: tope a 1,5 radios (~200 px; `[pantalla_tactil] recorrido`, en %), zona
  muerta 0,07 y curva t^1,6. Medido en diez pasos de 20 px: 133, 141, 152, 164, 178, 194, 212, 231, 252.
  Falta que el usuario lo pruebe lanzando.
- (Hipótesis anterior) Queda dentro del juego o de su traducción. Siguiente: comprobar si en PC con mando pasa igual; localizar
  quién lee el pad durante el lanzamiento (`MLB15_CTRL_TRACE`) y seguir cómo convierte lx/ly a decimal.

### Caras y estadio en negro (2026-11-13)

El usuario vio en negro la cara del jugador creado (RTTS) y el estadio de lejos en los cambios de entrada.
Reproducido en el S22 con la carrera `RTTS_010` (práctica de bateo; guion
`@MUSIC.SKX+6:start,+9:start,+5:derecha,+2:derecha,+2:derecha,+3:cruz,+4:abajo,+2:cruz,+12:cruz,+8:cruz,+8:cruz`,
capturas con `fuente\capturas_partido.py` + `hoja_capturas.py`). Con `PB_FB_MEMORIA=1` se veía bien: el parche 20
(«superficies solo en la GPU») dejaba sin copiar a la memoria del juego superficies que se componen pocas veces
(la cara del jugador creado) y que el juego luego lee de memoria.
- Parche 36: «solo GPU» únicamente si la superficie se ha dibujado en 60 fotogramas seguidos. Verificado: la cara
  de Joe Random se ve, 29-30 FPS.
- Parche 35: el camino del parche 19 (textura del fotograma anterior) también marca `pb_cpu`. No era la causa de la
  cara, pero es correcto.
- Sin verificar: el estadio negro de lejos (no se reprodujo en AT&T Park de día; el usuario lo vio en el de los Reds).
- APK con el logo nuevo de Project Baseball (icono adaptable).

### Palanca más rápida y mando reordenado (2026-11-13)

- La palanca izquierda se sentía lenta al moverse: venía del cambio del 11-nov (tope a 1,5 radios y curva t^1,6).
  Ahora tope a 1 radio (`[pantalla_tactil] recorrido` 100 por defecto) y curva t^1,2. Medido con `PB_PALANCA_TRAZA=1`
  y empujes de 20-140 px: 134, 150, 165, 191, 206, 229, 255 (antes 133 ... 212 a 140 px).
- A la derecha: la palanca derecha arriba (ay 0,70) y △○✕□ abajo (centro del rombo ay 0,30), al revés que antes.
  Comprobado en captura del menú.

### Volver desde otra app, videomarcador y x1,5 (2026-11-13)

- **Pantalla negra al volver desde otra app** (se oía pero no se veía): al pasar a segundo plano Android destruye la
  ventana y el juego seguía presentando en la superficie vieja (logcat: «BufferQueue has been abandoned»,
  `dequeueBuffer failed: No such device`). Parche 37: en segundo plano no se presenta y al volver
  (`SDL_APP_DIDENTERFOREGROUND`, avisado desde `arranque_android.c` con `gpu_android_ciclo`) o si adquirir imagen
  falla se crean superficie y swapchain nuevas (reintento cada 250 ms). Verificado: inicio del sistema y vuelta,
  la imagen vuelve, 29 FPS, Swappy se reactiva y la pantalla sigue a 30 Hz.
- **Videomarcador del estadio muy borroso a x2**: el parche 27 (resolución solo en la pantalla) dejaba a x1 la
  superficie donde se pinta la ficha del jugador. Encontrada por descarte (`PB_RES_TAMANOS`, traza
  `PB_TRAZA_SUP=1` con cada superficie creada, 25 capturas seguidas para descartar que fuera una animación): el
  juego la declara de **16x16**. Parche 38: las superficies de `PB_RES_TAMANOS` (por defecto `16x16`) siguen la
  resolución elegida. Verificado a x2: se ven la cara y el texto. Coste nulo (superficie diminuta).
- **Opción x1,5** (parche 39 + pantalla de opciones x1 / x1,5 / x2): la escala de cada superficie va en mitades
  (`pb_res2`: 2 = x1, 3 = x1,5, 4 = x2) y se usa como decimal en viewport, recorte, sesgo de profundidad y
  `res_multiplier`. `[video] media=1` (o `PB_RES15=1`). **Verificado en el S22 (`PB_RES15=1`)**: encuadre
  correcto en todo el partido, videomarcador nítido, 29-30 FPS, 37 °C, GPU ~65 %. Parche 39b: el log y `arranque.txt`
  dicen «x1,5» (antes salía «x1,5» y luego «x2»). También probado eligiendo x1,5 desde el ini
  (`resolucion=1`, `media=1`): log «x1,5», 30 FPS.
- **Estadio y cielo negros en las tomas lejanas (ARREGLADO, parche 42)**: al entrar al partido (presentación con los
  dos equipos formados en las líneas) todo lo que no era césped salía negro unos segundos; también en otras tomas
  lejanas. En el PC no pasa. Descartados: optimizaciones de Android (todas desactivadas), público, depth clamp (el
  Adreno 730 lo tiene; traza `[gpu] funciones`, parche 41). Con `PB_RESUMEN=t<seg>` (parche 40: resumen de escenas
  por tiempo, uno cada 2 s) se vio que el juego sí dibuja estadio y cielo con los mismos shaders que en la toma de
  bateo; quitando programas con `MLB15_V3K_SALTA` salió el culpable (fragmento `0x83A44518`, jugadores con
  esqueleto, 164 dibujos), pero no por el shader: el log decía **«escena llena 51179, vértices máx 16383 KB»**. El
  búfer de vértices por escena del parche 8 (16 MB) se llenaba y se descartaba todo lo que venía detrás (gradas,
  estadio, cielo). Ahora 32 MB (como el PC) e índices 6 MB (se midieron 2,7 MB con límite 3). Verificado: toma de
  entrada con estadio, gradas y cielo, 0 dibujos descartados, 28-30 FPS.
- **Público «de cartón» (parche 43 + opciones No / Cartón / Completo)**: las gradas ya son figuras planas, pero el
  atlas del que salen (~40 espectadores 3D con esqueleto, ~70 000 índices) se redibujaba cada fotograma. Con
  `[android] publico=2` (o `PB_PUBLICO=2`) se dibujan las figuras y el atlas solo cada `PB_PUBLICO_CADA` fotogramas
  (10: 3 veces por segundo). `publico`: 0 sin (por defecto), 1 completo, 2 cartón. Verificado: público visible en
  las gradas, 29-30 FPS; traducir dibujos 280 ms/s con público completo, 232 cartón, 236 sin público (el cartón
  cuesta en CPU lo mismo que no tener público). `fuente\medir_partido.py` mide GPU %, temperatura, FPS y ms/s (el %
  de GPU solo no compara bien: Android cambia la frecuencia y `gpuclk` no se puede leer sin root).
- Herramientas: `fuente\capturas_partido.py` (capturas periódicas por adb, `GUION=` y variables),
  `fuente\hoja_capturas.py` (hoja de miniaturas), `pruebas\_tira.py` (recorte del marcador en serie).

- **Opciones en español e inglés** (2026-11-14): selector «Idioma / Language» arriba en la pantalla de opciones ([android] idioma = es por defecto / en); todos los textos de OpcionesActivity con `t(es, en)`, más el aviso de permiso y «Cancelar» de ProjectBaseballActivity. El multijugador lleva la etiqueta EXPERIMENTAL y un aviso. Verificado en el S22 en los dos idiomas.

### 30 FPS más estables y el estadio negro otra vez (2026-11-14)

- **Lo que se ve en pantalla** (`[pantalla]` en compat_win.c: tiempo entre presentaciones de Swappy, cada 5 s):
  casi siempre 30 FPS exactos. Los «fotogramas lentos» del hilo del juego (`[lentos]`, ~23 % > 36 ms) los absorben
  el hilo GPU y Swappy; los tirones visibles reales eran el **2,4 %**, en ráfagas cada ~10 s (cada lanzamiento).
  SurfaceFlinger `--latency` no da datos de esta capa en Android 14.
- Descartados (medidos con `fuente\medir_tirones.py`): modo sostenido apagado (2,78 % y 67 °C: se queda
  encendido), resolución x1 (2,19 %: no es la GPU), lecturas del WAD (parche 44, medida: sin relación), ADPF (la
  sesión **no está disponible** en este teléfono; ahora con 3 hilos y objetivo 25 ms por si en otro sí).
  `fuente\medir_nucleos.py`: los hilos van en los núcleos grandes pero a ~1 GHz (modo sostenido).
- **Causa: `sceGxmFinish`** en ráfagas (10-21 cada lanzamiento) desde `sub_81032150` (el juego espera a la GPU
  para liberar recursos: fotos del videomarcador, fuegos, logotipos...), hasta 40 ms cada una. **Parche 45**:
  Finish ligero (vacía la cola del hilo GPU y completa solo las escenas que vuelven a la memoria del juego; la
  pantalla, solo GPU, no se espera). `PB_FINISH_COMPLETO=1` vuelve atrás. Tirones **2,41 % -> 1,07 %**.
- **Estadio negro de vuelta**: el parche 8 se comprobaba buscando «16u» y, tras el 42 (32 MB), se volvía a aplicar
  cada vez que se corría `aplicar.py` sobre la copia ya parcheada (pasó desde el parche 43): `#define` anidados y
  otra vez 16 MB en Android. Arreglada la comprobación; copia resincronizada y aplicar dos veces da 0 cambios.
  Además los **uniformes por escena** (3 MB) también se llenaban («escena llena 7160 (vértices 0)», máx. 3153 KB):
  **parche 46**, 6 MB.
- **Resultado** (x1,5, público de cartón, partido con guion 3 min): **0 escenas llenas, tirones visibles 0,77 %**,
  56 °C, toma de entrada con estadio y cielo. Memoria del juego ~1,06 GB.

### Generar libjuego.so dentro del teléfono (2026-11-14, en curso)

Para que la APK sirva sin PC (y sin repartir nada del juego): la app prepara `libjuego.so` la primera vez, como el
launcher de PC.
- `PreparacionActivity` (pantalla «Preparando el juego», ES/EN, barra de progreso): copia `assets/generador` a
  `files/generador`, `libarmrecomp.so emit eboot.elf` -> `juego.c` (~480 MB), `libpartir.so` (trozos de 12 MB; es
  la parte de partir/corregir de `recompilar.c` sacada a `fuente/android/movil/partir.c`), `libclang.so` en
  paralelo (núcleos-1, ~1,3 GB de memoria libre por clang, máx. 6; borra cada trozo al compilarlo), `liblld.so`
  contra `libmain.so` de la app. Deja `libjuego.so` + `libjuego.txt` (huella: tamaño y CRC del eboot + versionCode)
  en `ProjectBaseball/`. Pico ~1,1 GB en `files/gen`, se borra al acabar.
- `OpcionesActivity`: si hay `eboot.elf` y falta `libjuego.so` (o la huella no coincide) -> «el juego se preparará al
  tocar JUGAR» y JUGAR abre la preparación. Una `libjuego.so` puesta a mano sin huella se respeta.
- Herramientas como `lib*.so` en `app/libs/arm64-v8a` (Android solo deja ejecutar lo que viene en la APK;
  `extractNativeLibs="true"`). `fuente/preparar_generador.ps1` las compila/copia: armrecomp y partir con el NDK,
  clang y lld de LLVM 19.1.7 para Android (`fuente/llvm_host.cmd` = tblgen para Windows,
  `fuente/llvm_android.cmd` = clang+lld ARM64, solo AArch64, libc++ estática).
- **Medido en el S22 por adb** (`fuente/android/movil/preparar_prueba.sh`): armrecomp 5 s (C 417 MB), partir 3 s
  (35 trozos), clang 6 a la vez 1 494 s, lld 2 s: **25 min**, libjuego.so 134 MB, batería 42,7 °C. Esa libjuego.so
  juega igual que la del PC (30 FPS, 0,86 % de tirones, 0 trampas). clang usa 400-520 MB por trozo (el cálculo de
  hilos va con 700 MB). clang 85,5 MB y lld 45,3 MB; **APK con el generador: 54,5 MB**.
- **Probado desde la app (de principio a fin)**: sin libjuego.so, opciones -> «○ el juego se preparará al tocar
  JUGAR» -> JUGAR -> «Preparando el juego» (4 clang a la vez: el cálculo da 4 con ~3 GB libres) -> **«Listo,
  preparado en 26 min 5 s»**, libjuego.so + libjuego.txt en ProjectBaseball/. Partido con esa libjuego.so: 30 FPS,
  0,90 % de tirones, 0 trampas. Opciones: «✓ juego preparado».
- Respaldos en el teléfono: `libjuego_pc.so` (la de siempre) y `libjuego_movil.so` (la de la prueba por adb).
- Pendiente: sacar el eboot de la carpeta de Vita3K (eboot.bin) sin PC; acortar los 25 min (¿-O1 en trozos fríos?).

## Siguiente paso inmediato (antes de esto)

1. Versiones Android de los diálogos (`fuente\android\dialogos_android.c`): misma lógica que
   `hle_dialog.c`/`hle_savedialog.c` en su modo sin ventana (cargar = ranura más reciente, guardar =
   la que pide el juego, teclado = texto inicial). Más adelante, interfaz táctil propia.
2. `fuente\android\launcher_android.c`: las funciones `launcher_*`/`arranque` que usa el port, con
   rutas de Android (carpeta de la app; carpeta del juego `PCSA00511` copiada en
   `Android/data/com.projectbaseball.app/files/PCSA00511`; `ProjectBaseball.ini` en la misma carpeta).
3. Shaders propios precompilados a SPIR-V (`host\shaders\*.vert/.frag`) en vez de compilarlos con
   glslang 16 en el teléfono (`shc.c` fuera).
4. CMake de la app con todo (`libmain.so` = port + SDL2 + v3k + LibAtrac9) y primer arranque con un
   `libjuego.so` generado en el PC.
5. Generador de `libjuego.so`: armrecomp + `clang --target=aarch64-linux-android29` + `ld.lld -shared`
   con un `juego_base.c` para ELF.

## Fases

1. **Capa de compatibilidad** (`fuente\android\windows.h` propio): el subconjunto de Win32 que usa el
   port sobre pthreads/POSIX (CRITICAL_SECTION, CONDITION_VARIABLE, eventos, hilos, Sleep,
   QueryPerformanceCounter, Interlocked*, TLS, archivos básicos). Los fuentes del port quedan casi
   iguales a los de PC (fácil traer arreglos). Lo que es solo de PC (launcher Win32, opciones GDI+,
   texturas HD, recompilación, watchdog con SuspendThread) se sustituye por versiones Android.
2. **`libjuego.so`**: el C de armrecomp con `--target=aarch64-linux-android29 -fPIC`, `juego_base.c`
   para ELF (TLS nativa `__thread`, sin el directorio TLS de Windows) y enlace con `ld.lld -shared`.
   Las funciones del port que usa el juego se le pasan con una tabla (o el port se carga con
   `RTLD_GLOBAL`). minSdk 29 (Android 10): TLS ELF nativa (con 26 el NDK usa TLS emulada, lentísima
   para los registros de la CPU, que se leen en cada instrucción).
3. **Primera imagen en el teléfono**: menú del juego con Vulkan (SDL2 ventana Android, superficie,
   swapchain con la rotación del teléfono).
4. **Partido jugable**: pantalla táctil (la Vita tiene táctil: directo), mando Bluetooth (SDL2),
   audio (SDL2/AAudio), partidas guardadas en la carpeta de la app, carpeta del juego elegida por el
   usuario.
5. **Ajuste móvil**: resolución x1-x2, 30/60 FPS, temperatura. GPU Adreno: formatos (BC no existe en
   móvil, el port ya decodifica en la CPU), memoria compartida (ventaja: sin copias por PCIe).
6. **APK distribuible** y release en GitHub.

## Notas técnicas

- Rendimiento esperado: el hilo de dibujo usa ~0,6 de núcleo en el portátil (Core 7 240H). Un
  Cortex-X2 del 8 Gen 1 es más lento por núcleo; objetivo realista 30 FPS seguro, 60 a x1.
- `-march=native` no aplica: para Android se compila para `armv8.2-a` (el 8 Gen 1 es ARMv9, pero
  armv8.2 cubre cualquier móvil de 64 bits razonable).
- NEON escrito en C (fase 3 del plan de rendimiento) en ARM64 vuelve a ser NEON nativo.

### Ronda 60 FPS (2026-12-05)

- **Interruptor experimental `[android] fps=60`** (o `PB_FPS=60`): `pb_fps_objetivo()` en `compat_win.c` (Swappy a 16,7 ms),
  limitador a 62 (`launcher_android.c`) y pantalla a 60 Hz (`ProjectBaseballActivity.fijarFrecuencia`). La línea
  `[pantalla]` cuenta ahora en periodos del objetivo; `fuente/medir_tirones.py` entiende los dos formatos y guarda también
  las líneas `[fps]` y `[gputiempo]`. Sin opción en la pantalla de opciones (30 sigue por defecto).
- **Medido a 60** (partido con guion): x1,5 40-53 FPS (36,7 % de tirones), x1 38-41 (35,7 %), AP ~67 °C. El hilo de dibujo
  NO es el cuello (~6 ms por fotograma, ningún hilo pasa del 61 % en `top -H`). La GPU va al 81 % con el límite térmico
  del teléfono en `thermal_pwrlevel` 10-11 = **285 MHz de 818** (sigue así con el juego cerrado; el teléfono estaba
  cargando por USB).
- 16 escenas en vuelo (`MLB15_ESCENAS_VUELO=16`): desaparecen las esperas de «contexto» pero salen las de «todas» y los
  FPS no cambian (~44): **no es falta de escenas en vuelo**, es trabajo de GPU. `MLB15_ESCENAS_HISTO=1`: ~9 escenas
  por fotograma (el contador `[fps] escenas` no es por segundo).
- **Parche 47** (`PB_GPU_TIEMPOS=1`): timestamps de Vulkan por escena; cada 5 s `[gputiempo]` con ms de GPU por segundo y
  tipo de superficie. Resultado: la escena principal **720x408 (2 por fotograma) ~80 % de la GPU** (330-490 ms/s,
  3,9-5,6 ms por escena según lo caliente que esté), sombras 2048x1024 25-58, pantalla 960x544 10-39, el resto <20.
- **Parche 48** (`PB_V3K_UBO=1`): datos de los shaders v3k en UBO en vez de SSBO. Imagen correcta, **sin ganancia**:
  apagado por defecto. `MLB15_V3K_REG_CERO=0` (sin poner a cero los bancos de registros): **sin ganancia**.
- Pendiente: medir con timestamps la escena principal a x1 frente a x1,5 (la prueba a x1 por FPS no vale: el teléfono
  estaba más caliente) y en frío / sin cargar para ver la GPU sin el límite térmico. Si el coste es de geometría (~1 150
  dibujos y ~377 000 índices por escena), las vías son menos dibujos (público, estadio cacheado/agrupado) y menos pases.
- **x1 frente a x1,5 con timestamps** (seguidos, mismo calor): escena principal ~3,7-5,3 ms a x1 y ~5,4-6,6 a x1,5 (los
  píxeles son ~25 % de su coste; el resto, geometría/dibujos). La GPU hace siempre ~600 ms/s de escenas: **saturada a
  285 MHz**. 60 fijos no caben con el teléfono caliente sin quitar ~40 % del trabajo.
- **40 FPS a 120 Hz (HECHO)**: `[android] fps=40` → Swappy a 25 ms (`1e9 / pb_fps_objetivo()`), limitador a 42 y pantalla a
  120 Hz (3 refrescos por fotograma: ritmo uniforme). Medido (`pruebas/tirones_fps40.txt`, partido con guion, AP 63 °C,
  teléfono caliente): **39,5-40 FPS, 2,3 % de tirones** (60 fijos: 36 %), pantalla confirmada a 120 Hz
  (`dumpsys display`: modo 8, frameRateOverride 120). Selector **«Fotogramas por segundo: 30 / 40 (120 Hz)»** en la
  pantalla de opciones (ES/EN), 30 por defecto; 60 solo a mano en el ini. Sin probar: multijugador con uno a 30 y otro
  a 40, y una partida larga a 40 (temperatura).
- **Recortar geometría: qué pesa en la escena principal** (A/B con `MLB15_V3K_SALTA`, timestamps, teléfono caliente):
  base ~11,5 ms por fotograma; sin el estadio (fgxp 8395EDD0, 83A22050, 839611D0: ~640 dibujos, 133 000 índices)
  ~6,8 ms y casi 60 FPS (3,2 % de tirones); sin los 113 dibujos diminutos (83955048) **nada**; sin diminutos + público
  (83A1DD08) ~9,3 ms. No es coste por dibujo: es el trabajo del estadio (vértices + píxeles) y del público.
- **Shaders v3k optimizados con `spirv-opt -O`** (NDK `shader-tools`): quita casi todo el tráfico de los arrays de
  registros privados (pa/sa/r/outs: 197 OpAccessChain → 26) pero **no baja nada**: con solo los 5 shaders de
  estadio/público sustituidos, la escena principal da 5,4 ms por escena (base 5,0-5,4). Con los 261 sustituidos el juego
  cae a ~8 FPS (sin investigar). El compilador del Adreno ya hace esa promoción: **el código de los shaders no es el
  cuello**. Queda el **parche 49** (`PB_SPV_CARGA=carpeta`: carga `<gxp>.spv` sustituto) como herramienta de prueba,
  apagado si no se pone la variable. Las fuentes de SPIRV-Tools vienen en el NDK
  (`sources/third_party/shaderc/third_party/spirv-tools`) por si algún día hiciera falta optimizar en el teléfono.
- Conclusión: para pasar de 40 hacia 60 con el teléfono caliente (GPU a 285 MHz) hay que quitar trabajo visible
  (público, estadio simplificado) o probar en frío/sin cargar, donde la GPU tiene casi 3 veces más reloj.
- **Público «reducido» (parche 50, `[android] publico=3` / `PB_PUBLICO=3`, solo a mano en el ini; quitado del menú por no ganar nada, el menú lo muestra como «Cartón»)**:
  como el cartón y además una figura de cada dos. Las figuras de las gradas son instancias de un mismo cuadro (6 índices,
  20-354 instancias por tanda, camino crudo): se dobla el paso de los datos por instancia y se dibuja la mitad. Imagen
  verificada (`pruebas/publico_reducido_inst.png`: grada a medio llenar, sin fallos). **Medido: no gana nada.** A 60 FPS
  (GPU saturada) reducido / cartón / sin público dan lo mismo: 5 737 / 5 509 / 5 348 fotos, 34 / 36 / 34 % de tirones,
  escena principal ~4,8 ms en los tres. El público cuesta casi nada en la GPU: los ~2 ms del A/B anterior
  (diminutos + público) eran ruido de temperatura.
- **Ojo al medir a 40 FPS**: la GPU no va saturada y el teléfono le baja el reloj hasta llenar el tiempo, así que los
  ms/s de `[gputiempo]` salen iguales aunque haya menos trabajo (reducido/cartón/sin a 40: ~500 ms/s los tres). Las
  comparaciones de coste se hacen a 60.

### Arranque directo al menú principal (2026-12-05)

- Ahora el usuario SÍ quiere saltar la intro (antes se dejó como el original). **Parche 51**, `[android]
  arranque_rapido=1` por defecto (o `PB_ARRANQUE_RAPIDO`), interruptor «Ir directo al menú principal (saltar
  logos)» en la pantalla de opciones.
- Logos: máquina de estados `sub_8103010C`. Fase en `0x81E4FB38` (0 espera, 1 fundido de entrada, 2 logo quieto,
  3 fundido de salida, 4 terminados, 5 fin), logo en `0x81E4FB3C`, inicio de los fundidos en `0x81E4FB70` (duración
  1 s en `FB6C`), inicio del logo quieto en `0x81E4FB58` (duración por logo en la tabla `0x81F1592C`, 12 bytes por
  entrada), cuenta atrás en `0x81E4FB4C`; tiempo en µs de `sceKernelGetProcessTimeWide` (`sub_81838986`). En cada
  fotograma (hle_display.c), mientras la fase sea 0-3, los dos inicios se ponen 30 s atrás y la cuenta a 0: cada
  fase dura un fotograma. Se deja de tocar al llegar a la fase 4. El cargador (`sub_81030B96`) esperaba a la fase 4
  (hasta 21,6 s): ahora sigue en cuanto termina de cargar.
- Título: guion interno `@MUSIC.SKX+3:start` (solo si no hay `MLB15_PAD_GUION`; `PB_ARRANQUE_GUION` lo cambia),
  sin tocar el diálogo de partidas guardadas.
- Medido (`fuente\medir_arranque_rapido.py`, capturas cada 1,5 s): **menú principal a los 22,7 s (antes 39 s)**;
  logos terminados en el fotograma 351 (antes 829). Lo que queda es la carga de verdad (pantalla de carga con un
  jugador y el título ~3 s antes de que acepte START).
- **Corrección (mismo día): sin logos del todo.** El usuario seguía viendo los logos: con la traza se vio que el logo
  quieto ya duraba un fotograma, pero **los fundidos van por fotogramas** (~42 cada uno, 1,4 s), no por tiempo, así
  que cada logo seguía ~3 s. Ahora, mientras la fase sea 0-3, se pone directamente a 4 («terminados»): no se dibuja
  ninguno y la máquina pasa a 5 en el fotograma 6. Medido: **menú principal a los 15 s** (con fundidos acortados
  22,7 s; original 39 s). Queda: pantalla negra al abrir (~6 s de carga), textos legales, aviso de guardado
  automático y el título ~3 s. Con `arranque_rapido=0` el arranque es el original (comprobado:
  `pruebas/comparar_arranque.png`).
- **Versión final (mismo día): sin pantalla de título ni pulsar START/X.** El usuario quería entrar al menú sin
  pulsar nada. Dos cosas más:
  - La pantalla negra de ~5 s era `sub_81001B7A`: pide al objeto el tiempo transcurrido (`vtbl[0x60]`) y duerme
    `5 000 000 − t + 1000` µs (tiempo mínimo del aviso, que con los logos ya se cumplía). En
    `vita_hle_sceKernelDelayThread` (hle_mlb15.c) se salta esa pausa una vez: hilo «main», 1-5,001 s, primeros 30 s.
  - El juego ya trae la acción **«SkipTitleOnWarmBoot»** (tabla de acciones del título en `0x81D04470`, tríos
    nombre/manejador/0) → `sub_810393AE`, que lanza «TitleScreen_ToMain» por el gestor de UI (`*0x81E52680`). En
    frío no actúa porque el byte `obj+0xA5` vale 1. Como se llama por la tabla (indirecta), hooks.c lo engancha con
    `vita_dispatch_override(0x810393AE)` y pone ese byte a 0 antes de llamar al original.
  - Se quitó el guion interno `@MUSIC.SKX+3:start` de input.c (ya no hace falta). Con `MLB15_PAD_GUION` el arranque
    es el original (los guiones de prueba esperan el título).
  - Medido (`directo2`): **menú principal a los 7,5 s (original 39 s)**. Queda: logo de carga ~1,5 s, textos legales
    y la pantalla de carga con Posey ~3 s mientras carga de verdad (64 MB). Regresión `guion_ok`: llega a
    BATTER_UP, tirones 3,22 % a 40 FPS. Sin probar: multijugador (`--multi`) con arranque rápido.
- **Sin opción en pantalla (mismo día).** El usuario lo ve bien y quiere el menú de opciones menos cargado: se quitó
  el interruptor «Ir directo al menú principal» de `OpcionesActivity`. Al guardar se escribe siempre
  `arranque_rapido=1` (si alguien lo había apagado, vuelve a estar activo). Para pruebas sigue
  `PB_ARRANQUE_RAPIDO=0` en `entorno.txt` (o la clave del ini a mano). Verificado en captura
  (`pruebas/opciones_sin_rapido2.png`).

### Fotos del juego en la galería (2026-12-05)

- El usuario veía «un montón de PNG del juego» en la galería. Eran ~280 PNG de `ProjectBaseball/PCSA00511`: las
  páginas del manual de la Vita (`sce_sys/manual`, `manual/02`, `manual/03`), los iconos de partidas guardadas
  (`PSP2/SAVEICON`, `PREVICON`) y `livearea`. Más 4 capturas de pruebas mías en la raíz (`/sdcard/op*.png`,
  `ubo*.png`, de hacer `screencap` en el teléfono: borradas; las herramientas usan `exec-out screencap`, que no
  deja nada en el teléfono).
- Arreglo: `Ini.sinGaleria()` (en el constructor de `Ini`, que se usa al abrir cualquier pantalla) crea
  `/sdcard/ProjectBaseball/.nomedia`. Para quitar lo que ya estaba indexado se reescaneó la carpeta
  (`MEDIA_SCANNER_SCAN_FILE`): MediaStore pasó de 287 entradas del juego a 0; el resto de fotos del usuario intactas.

### Detección automática del juego instalado en Vita3K (2026-12-05)

- Pedido: que al instalar la APK encuentre sola el juego y el eboot si el teléfono ya tiene Vita3K.
- Cómo lo guarda Vita3K (comprobado con el de PC, `%APPDATA%\Vita3K\Vita3K`): `ux0/app/PCSA00511` con los `.arc`
  **ya en claro** (`PSAR`), que sirven tal cual, y su `eboot.bin` **cifrado** (NPDRM, segmentos con cifrado=1). El
  eboot descifrado solo existe si en Vita3K se usa «Decrypt All SELF» (menú contextual del juego):
  `<carpeta de Vita3K>/cache/decrypted_selfs/PCSA00511/eboot.bin`. No se descifra NPDRM en la app (harían falta
  las claves de Sony).
- Nuevo `Vita3K.java`: busca en la memoria interna y en las SD carpetas conocidas (`Android/data/org.vita3k.emulator/
  files/vita`, `Vita3K`, `vita3k`...) y, además, cualquier carpeta con `ux0/app/PCSA00511` o `cache/decrypted_selfs`
  hasta 4 niveles (como mucho 4000 carpetas, sin entrar en DCIM, Pictures, WhatsApp...). `OpcionesActivity.comprobar()`
  la usa cuando falta algo: apunta `[juego] carpeta` a la carpeta de Vita3K (sin copiar 4 GB; el launcher ya admitía
  carpeta externa) y convierte su eboot descifrado a `ProjectBaseball/eboot.elf`. Si solo está el cifrado:
  «en Vita3K mantén pulsado MLB 15 → «Decrypt All SELF» y vuelve aquí» (se vuelve a buscar en cada `onResume`).
  Si Vita3K está instalado (`<queries>` en el manifiesto) pero no se ve el juego: aviso de que Android 11+ no deja
  leer `Android/data` y de que se cambie la carpeta del emulador a la memoria interna.
- Probado en el S22 simulando Vita3K (juego movido a `/sdcard/Vita3K/ux0/app`, sin `eboot.elf`): A) solo el eboot
  cifrado → «✓ Carpeta del juego (de Vita3K) ✗ falta el eboot: … Decrypt All SELF»; B) con
  `cache/decrypted_selfs/PCSA00511/eboot.bin` → todo en verde, `eboot.elf` idéntico, y el juego arrancó directo al
  menú leyendo de la carpeta de Vita3K (`juego: /storage/emulated/0/Vita3K/ux0/app/PCSA00511`). Todo restaurado.
- Sin probar: Vita3K real en Android (no está instalado en el S22): confirmar el nombre del paquete, si su carpeta por
  defecto está en `Android/data` (entonces no se puede leer) y que «Decrypt All SELF» existe en la versión Android.

### Compatibilidad con otros móviles: informe de cierres (2026-12-05)

- El usuario probó la APK en un **Redmi Note 14** y «no abre», sin más datos (no tenemos el teléfono ni su logcat).
  Revisado lo que podría bloquearla: `minSdk 29` (Android 10+), solo `arm64-v8a`, Vulkan 1.1 con funciones
  opcionales (depthClamp/anisotropía solo si están), `uses-feature vulkan.version 0x400003` (= 1.0.3, no bloquea),
  `-march=armv8.2-a` al preparar (vale para Helio G99 / Dimensity 7025). Nada concluyente: la causa depende de lo
  que pase en ese teléfono (Mali / PowerVR, memoria, HyperOS).
- Añadido para poder diagnosticarlo en cualquier móvil:
  - `App.java` (Application, en el manifiesto) instala `Fallos.instalar()`: los fallos de Java se guardan en la
    carpeta privada (`ultimo_error.txt`) y en `ProjectBaseball/datos/error_app.txt`.
  - Al abrir, `OpcionesActivity` llama a `Fallos.avisar()`: lee el último cierre anormal de Android
    (`getHistoricalProcessExitReasons`, Android 11+: fallo nativo, Java, ANR, falta de memoria, señal…; ignora
    salidas normales y «forzar detención») y lo enseña una vez con teléfono, Android, chip (`Build.SOC_MODEL`), ABI y
    las últimas líneas de `datos/arranque.txt` si son de esa sesión, con botón **Enviar** (compartir texto).
  - `comprobar()` va envuelto en try/catch: un error comprobando archivos en otro móvil ya no cierra la app.
- Probado en el S22: fallo nativo forzado (`run-as … kill -SEGV`) en la pantalla de opciones y en pleno juego → al
  volver a abrir sale el informe (con las líneas de arranque de esa sesión); abriéndola normal, sin aviso.
- Pendiente: que el usuario instale esta APK en el Redmi Note 14 y mande el informe (o una captura) para arreglar la
  causa real.

### Evaluación de consumo: qué se puede bajar sin cambiar el juego (2026-12-05)

- Pedido: que consuma menos y se juegue igual. Medido en partido (guion, 60 s, `medir_android.py`), ajustes del
  usuario (x1,5, FXAA, sombras, cartón, 30 FPS): **CPU 1,72-1,81 núcleos, A710 a ~2 000 MHz, GPU 72 % a ~230-250
  MHz, 30,0 FPS sin tirones**. Por hilo (`/proc`, 30 s): Display Engine 53 %, hilo de Vulkan (Thread-4) 48 %,
  principal del juego 25 %, 3× Kinematics ~9 %, 2× KineCore ~6 %; tiempo de núcleo (kernel) solo el 14 % del total:
  casi todo es trabajo real, no esperas activas.
- Probado (mismas condiciones, trabajo GPU ≈ ocupación × MHz):
  - x1 en vez de x1,5: GPU −12 %, CPU igual, CPU máx. 64,6 °C (frente a ~69-72). Imagen algo más blanda.
  - Sin FXAA: GPU −7 %.
  - Trabajadores del juego en los A510 (`PB_AFIN_RESTO=F`, y además críticos sin X2 `PB_AFIN_CRITICOS=70`): los A710
    bajan ~200 MHz pero los A510 suben a ~1,6 GHz y la CPU total pasa a 2,8 núcleos, temperatura igual: **no compensa**.
  - Todos los dibujos por el camino viejo de vértices (`MLB15_VERTICES_CPU=1`): solo +0,11 núcleos. El 17 % que aún va
    por ahí (formato que el Adreno no lee como vértice 65 %, desalineado 35 %) costaría ~0,02-0,04 núcleos: **no compensa**.
- Perfil (`PB_PERFIL`): Display Engine = `draw_v3k` (traducción de dibujos); hilo Vulkan = `gpu_draw_v3k_crudo_impl` +
  memcpy de vértices + driver Adreno (descriptores). Es el trabajo de traducir ~1 150 dibujos por fotograma: recortarlo
  de verdad pide reestructurar (subir menos datos por dibujo, menos llamadas a Vulkan), horas de trabajo y poco seguro.
- Conclusión: a 30 FPS lo que más baja el consumo sin tocar la jugabilidad es la imagen (x1 y sin FXAA: GPU ~−18 %
  juntos, sin medir combinado: el teléfono se desconectó). 40 FPS cuesta ~+33 %.
- Pendiente: medir x1 + sin FXAA juntos y decidir con el usuario un «modo ahorro»; si quiere más, la vía de código es
  reducir copias/descriptores del hilo Vulkan.
- **Medido junto (reconectado):** x1 + sin FXAA (`c_ahorro`) frente a los ajustes del usuario (`c_base3`), uno tras
  otro: GPU 65 % a 220 MHz frente a 74 % a 242 MHz (**trabajo de GPU −20 %**), A710 1 888 frente a 2 144 MHz (−12 %),
  CPU total igual (1,83 núcleos), 30,0 FPS sin tirones en los dos; temperatura igual (teléfono ya caliente tras
  muchas pruebas). `entorno.txt` del teléfono borrado (había quedado el guion de la prueba cortada).

### Calor a 40 FPS (2026-12-06)

- El usuario: a 40 FPS el teléfono se pone muy caliente ya al iniciar. Medido en partido, 60 s cada uno, seguidos y con
  el teléfono cargando: 30 FPS (`c_base3`) CPU 1,82 núcleos, GPU 74 % a 242 MHz, CPU máx. 68,7 °C. 40 FPS (`c40_base`)
  CPU 2,02 núcleos, GPU 75 % a 301 MHz (+26 % de trabajo), X2 a 1 916 MHz (frente a 1 612), **CPU máx. 76,9 °C**. 40 con
  x1 y sin FXAA (`c40_ahorro`): GPU 65 % a 263 MHz (como a 30), CPU igual, CPU máx. 74,2 °C.
- El calor de 40 viene sobre todo de la CPU. Bajar la calidad solo compensa la GPU. Idea pendiente: volver solo a
  30 FPS cuando Android avise de calor (`PowerManager.getCurrentThermalStatus`).
- **Decisión del usuario: 40 FPS quitado** (2026-12-06). Fuera el selector del menú; `guardar()` escribe siempre
  `[android] fps=30` (también al pulsar Jugar, así que un ini con 40 vuelve a 30). Verificado en el S22: ini `fps=30`,
  pantalla a 30 Hz. El código nativo de 40/60 se queda (`PB_FPS` en `entorno.txt`) solo para pruebas.

### Congelado al cambiar jugadores en el roster (parches 60 y 61, 2026-12-23)

Los jugadores sin foto (ligas menores) se dibujan con una cara 3D. Eso destapó dos fallos del port:

- **El congelado (p61, gpu_vk.c):** al intercambiar dos jugadores sin foto en Options > Roster Control > Player Movement, el juego
  borra las caras viejas a mitad de una escena y llama a `sceGxmFinish`. El hilo GPU tiene `g_cs` desde el principio hasta el final de
  la escena; el principal esperaba ese cerrojo y la escena la tenía que cerrar él. Bloqueo para siempre. Ahora, con una escena
  abierta, la espera va por la cola (`CQ_COMPLETA`) y la hace el hilo GPU. Señal en log.txt: `[gxm] espera a la GPU con una escena abierta`.
- **Memoria agotada (p60, hle_kernel.c y gxm.c):** cada cara pide unos 40 bloques «RTdriver», y crear jugador en RTTS uno por
  fotograma. Los números de bloque no se reutilizaban: a los 4095 todo daba «SIN MEMORIA» (unos 100 jugadores vistos, o ~1 min
  creando jugador). Ahora se reutilizan, igual que los render targets y objetos de sincronización.
- **Cómo se encontró:** `datos/pilas.txt` (lo escribe el vigilante a los 30 s sin fotogramas) y el dueño del mutex leído de
  `/proc/<pid>/mem` con `run-as`. Ojo: los «60 FPS» en pantalla no valen como señal de vida; es la última imagen.
- **Probado en el S22:** el mismo cambio se congela con la versión anterior (dos veces, una recién abierto el juego) y funciona con
  esta. Cuatro intercambios sin foto, uno de ellos tras más de 6000 pedidos de memoria, sin ningún «SIN MEMORIA». Sin probar: traspasos dentro de
  Franchise y guardar el roster cambiado.

### Teclado para escribir nombres (2026-12-23)

`sceImeDialog` abre un cuadro con el teclado de Android: `ime_init`/`ime_mira` en `dialogos_android.c` y `abrirTeclado` en
`ProjectBaseballActivity.java`. Antes devolvía al momento el texto inicial y en Road to the Show no se podía poner nombre.

- No bloquea: el juego sigue dibujando y pregunta el estado en cada fotograma. Con `MLB15_PAD_GUION` (pruebas) no se abre.
- El juego solo guarda ASCII (`mbstowcs`/`_Wctob`): al aceptar se quitan los acentos («Peña» -> «Pena»). Sin eso se perdía la ñ.
- Probado en el S22 en RTTS: nombre y apellido, aceptar (botón y tecla del teclado), cancelar, largo máximo (11), nombre vacío (el
  juego avisa y conserva el que había) y una notificación encima. Sin probar: otras pantallas con texto y mando Bluetooth.

### Panorámico real (parche 59, 2026-12-22)

Opción «Pantalla en el partido: 16:9 / Panorámica» (`[video] panoramico`, `PB_PANO`; apagada por defecto). Durante el partido la
imagen llena la pantalla y se ve más campo a los lados, sin estirar ni recortar. Los menús siguen en 16:9.

- **Cámara:** la «Game Camera» está en `[0x81E60CA8]`; su objeto de proyección en `+0x468` y la proporción en `+0x20` (16/9 de
  fábrica). `pb_pano_camara` (hle_display.c) pone la de la ventana en cada fotograma. El juego calcula con ella la proyección y
  también lo que se ve, así que no faltan gradas ni jugadores en los bordes. No toca `libjuego.so`.
- **Ojo, «proporción automática»:** el bit 2 de `+0x6C` de la proyección se copia (sub_813D79DC) a «RenderCamera», la que dibuja, y
  con él puesto esa vuelve a 960/544. La primera versión del parche no lo quitaba y la imagen salía solo estirada un 21 %. Ahora se
  quita durante el partido y se repone al salir. Para comprobarlo: comparar con una captura 16:9; el centro debe coincidir.
- **Presentación:** el partido se dibuja y se presenta a 720x408 y los menús a 960x544; solo la de 720x408 va a todo lo ancho.
  Máximo 2,40:1; en ventanas de menos de 1,80:1 no hace nada. «Ampliar imagen» no se usa con el panorámico.
- **Marcador:** todo lo plano usa una cámara fija («ElementRenderer»: x de 0 a 960 a distancia 480). gxm.c la reconoce por la
  matriz y encoge esos dibujos hacia el centro; los que ocupan todo el ancho (fundidos, franjas) se dejan. La zona de strike y
  las marcas de los lanzamientos usan la cámara del campo y salen bien solas.
- **Toques:** se miden sobre el cuadro 16:9 del centro. PAUSE es de deslizar, no de tocar (igual que en 16:9).
- **Comprobado en el S22** (`fuente/ver_partido.py`, capturas en `pruebas/ver_*`): bateo, lanzamiento, jugada de campo, árbitro,
  paneos del estadio, pausa y repetición, en un solo estadio (AT&T Park, de día).
- **Sin comprobar:** otros estadios y modos (Home Run Derby, Road to the Show), partido entero, multijugador y otros teléfonos.
  Lo que se dibuja con `sub_81AF3FA0` (análisis del swing) podría quedar algo corrido si sale lejos del centro.
- **Coste:** ninguno medible en 60 s a Máximos (x1,5 + FXAA), alternando: panorámica 56,1 y 59,0 FPS; 16:9 59,2 y 55,1
  (`pruebas/g60_pn1/nn1/nn2/pn2.txt`). Partido de 270 s en panorámica: 45,4 de media, de 39,4 a 42,5 °C (sin pareja en 16:9).

### Menú nuevo (2026-12-23)

- `OpcionesActivity.java` rehecha: portada (estado, JUGAR y cuatro apartados) y Gráficos / Controles / Multijugador / Ajustes. Diseño
  elegido por el usuario entre dos (`pruebas/diseno_launcher/menu_nuevo.png`; el descartado es `menu_marcador.png`).
- Quitados «Brillo», «Nitidez» y «Ampliar imagen»: al guardar se escriben siempre 85, 35 y 100. El port sigue leyendo las claves.
- La muestra de Controles es el propio `MandoEnPantalla` en pequeño (`muestra()`: sin toques ni atenuado).
- Se guarda al volver a la portada, al salir de la app y al tocar JUGAR. Atrás vuelve a la portada.
- Portada: `res/drawable-nodpi/portada.webp` (= `docs/logo_original.webp`). Sin barra de navegación y usando también la zona de la cámara.
- Probado en el S22: guardar, inglés, restaurar, código no válido, sin eboot, 640x360 dp simulado y JUGAR hasta el menú del juego.

### Eboot de otra versión: se comprueba antes de preparar (0.4.0, 2026-12-28)

- Aviso de un jugador (issue 1 de GitHub): «lld: 1 (... vita_func_81B078C8 failed: symbol not defined)» al preparar.
- El port solo vale para el ejecutable de **PCSA00511 con la actualización 1.01**. Con otro, la preparación llegaba hasta el
  enlazado (~25 min) y fallaba ahí. Mensaje reproducido en el PC enlazando sin esa función. Que el suyo sea el 1.00 es lo más
  probable, no está confirmado.
- `Eboot.compatible()`: forma de los dos segmentos y CRC de dos funciones. No mira el archivo entero (la cabecera cambia según el
  descifrador). La portada dice «El eboot no es de la versión 1.01», ofrece «Elegir eboot.bin» y no deja empezar.
- Un eboot equivocado ya no pisa el bueno, y si el guardado no vale se busca otro en ProjectBaseball/, PCSA00511/ y Vita3K.
- La huella de `libjuego.txt` usa `GENERADOR` (3) en vez del versionCode: al pasar de la 0.3.0 a la 0.4.0 no hay que preparar otra vez.
- Probado en el PC con `Eboot.java` (9 casos) y en el S22: aviso con un eboot alterado, JUGAR no empieza, se recupera solo si hay un
  eboot.bin bueno al lado, la huella de la 0.3.0 sigue valiendo y el juego abre a 30 FPS. Sin probar con un eboot 1.00 de verdad.

### Perfiles gráficos y «Enviar informe» (0.4.0, 2026-12-28)

- **Perfiles** (Gráficos, `PERFIL` en `OpcionesActivity`): Ahorro (x1, sin suavizado, sombras ni jugadores en alta, sin público), Equilibrado
  (los valores de fábrica) y Calidad (x2, todo encendido, público de cartón). Los tres a 30 FPS. No tocan 16:9 / panorámica ni los avisos de
  FPS y temperatura. No se guarda nada nuevo en el ini: el perfil marcado se deduce de las opciones; si no coincide, ninguno.
- **Informe** (`Informe.java`): en Ajustes, en el aviso de cierre y en «No se pudo preparar el juego». Lleva versión, teléfono, RAM, espacio, opciones,
  estado de los archivos, último error de preparación, último cierre y el final de `datos/arranque.txt`. Tapa las IP.
  - La app no envía nada: abre `issues/new` de GitHub ya escrito (lo publica el jugador) o el menú de compartir.
  - Límite de la dirección: 3800 letras. Medido: con 5000 GitHub responde error 500 a quien no ha iniciado sesión; con 4000, bien. Si no
    cabe se quitan primero las líneas más viejas del registro.
- **Medido** (S22 Ultra, 60 s de partido): perfil Calidad a 29,1 FPS de media, 1,58 núcleos de CPU, GPU al 71 %, piel 38,6 °C al final.
  Hay algún tirón suelto (0-5,6 % de las fotos según el tramo). Ahorro y Equilibrado no se midieron en partido esta vez.

### Memoria: descriptores más pequeños (parche 62, 0.4.0, 2026-12-31)

- Aviso de un jugador (Xiaomi 24115RA8EG, Adreno 810, 1884 MB disponibles, v0.3.0): Android lo cerraba por falta de memoria al arrancar.
- Cada una de las 10 escenas en vuelo reservaba 16384 + 32768 conjuntos de descriptores (~165 MB en el Adreno 730). Desde el p55
  (conjuntos permanentes) casi no se usan. Ahora los pools son 32 veces menores; si una escena los llena, `ds_pide()` crea para ella
  uno del tamaño antiguo. `PB_POOLS_DIV=1` en `entorno.txt` vuelve atrás; hasta 4096 los hace más pequeños, para pruebas.
- **Medido** (S22 Ultra): arranque 3140 -> 1499 MB; partido 3797 -> 2164 MB a 30,0 FPS; con x2, público completo y todo activado, 2251 MB
  a 30,0 FPS. Sin dibujos descartados.
- `MLB15_ESCENAS_VUELO=4` baja el partido a 1767 MB, pero con 29,4 FPS y un tramo a 24,6. Se dejan 10 por defecto.
- Ampliación forzada en los menús (`PB_POOLS_DIV=4096` + `PB_SIN_SETS_FIJOS=1`): salta en las 10 escenas, sin descartes.
- Sin probar: el Xiaomi, otros estadios, partidas largas. Sin hacer: elegir las escenas según la memoria libre.

### Ventana de partidas guardadas (0.4.0, 2026-12-31)

- Aviso de jugadores: «creo un jugador en RTTS y después no me abre». Los guardados estaban bien. Con la lista abierta, tocar la ✕ de la
  pantalla cae fuera de la ventana y Android la cancelaba sin avisar.
- `elegirPartida` / `mostrarPartidas` / `confirmar` (`ProjectBaseballActivity.java`): los toques fuera no hacen nada, tocar una partida la
  marca y el botón la carga o guarda. Confirmación antes de reemplazar o borrar; al borrar no sale nada marcado. Español e inglés.
- Mando: cruceta, A acepta, B cancela. La lista toma el foco fuera del modo táctil; si no, Android se queda con la primera pulsación.
- Al guardar, el juego enfoca siempre la primera ranura, aunque esté abierta otra partida. `lista()` (`dialogos_android.c`) marca la última
  cargada o guardada desde la lista (`g_ultima`) y, si no hay, la primera vacía.
- El juego guarda solo la carrera nueva al pulsar START en el cartel de bienvenida; antes de eso no hay nada guardado.
- **Probado en el S22:** RTTS y Franquicia, cargar, guardar en ranura vacía y borrar; reemplazar en Franquicia; mando simulado por adb.
  Sin probar: mando Bluetooth de verdad, sliders, rosters y Postseason (usan la misma ventana).

### Editor de botones y menú dentro del juego (parche 63, 0.4.0, 2026-12-31)

- **Editor** (`editor()` en `OpcionesActivity`, `edita()` en `MandoEnPantalla`): cada control tiene sitio y tamaño (50-200 %) en
  `[pantalla_tactil] pos_<id>=I|D|C,x,y,%`, medido desde el borde más cercano. Vacío = de fábrica. Nada se sale de la pantalla.
- **Menú** (`MenuJuegoActivity`, hereda de `OpcionesActivity`): actividad transparente encima del juego, abierta con el engranaje o Atrás (no el de
  un mando). El juego pasó de `singleInstance` a `singleTask` para que vayan en la misma tarea. Tocar el icono con el juego abierto vuelve a él.
- **Pausa:** el hilo del juego espera en `present()` y el sonido en `sceAudioOutOutput`; con cada cambio pasan 4 fotogramas para verlo.
  En multijugador no se pausa.
- **En caliente:** Java guarda el ini y sube `pb_opc_gen`; cada opción guardada en un `static` se relee (`PB_RELEE`). Van resolución, FPS (Swappy,
  limitador y pantalla), panorámica, público, sombras, suavizado y avisos. Jugadores en alta no: se elige al cargar archivos.
- **Resolución:** las superficies de la anterior se apartan (`pb_ret`) y se reutilizan; no se destruye nada. `MAX_TARGETS` 64 -> 112 (se vieron
  59 creadas); las búsquedas de cada dibujo solo miran las usadas (`g_tgt_n`).
- **Ventana al volver:** a veces nacía de 2241x954 con las barras de Android y la imagen quedaba deformada (fallo anterior). Se vigila ~10 s y se rehace.
- **Probado en el S22:** todas las opciones durante un partido; dos capturas en pausa separadas 8 s, idénticas; 30,0 FPS antes y después; memoria
  2188 -> 2286 MB tras pasar por las tres resoluciones; volver de Inicio 6 veces (3 con la medida mala, las 3 corregidas); inglés; mando simulado.
- **Sin probar:** multijugador, mando Bluetooth real, otros teléfonos, sesiones largas. El silencio en pausa no se comprobó de oído.
