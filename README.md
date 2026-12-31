# Project Baseball para Android

Port nativo de **MLB 15 The Show** (PS Vita) para teléfonos Android, hermano del port de PC
[Project Baseball](https://github.com/elpapolo200/Project-Baseball). El juego de la Vita se traduce a código
nativo ARM64 y sus gráficos van por Vulkan en la GPU del teléfono (con el traductor de shaders de Vita3K).

> **Este repositorio y la APK no contienen nada del juego.** Necesitas tu propia copia de MLB 15 The Show
> (PCSA00511). Ni el código ni los datos del juego se distribuyen aquí.

**Estado:** versión de pruebas (prerelease). Probado sobre todo en un Samsung Galaxy S22 Ultra.

## Qué necesitas

- Teléfono **ARM64 con Android 10 o superior** y Vulkan 1.1.
- Unos 2 GB libres (para preparar el juego la primera vez).
- MLB 15 The Show **PCSA00511 con la actualización 1.01** instalada. Con el eboot de otra versión no funciona.
- En la memoria interna, una carpeta llamada `ProjectBaseball` (junto a `Download`, `DCIM`...) con:

```
ProjectBaseball/
    PCSA00511/     tu carpeta del juego DESCIFRADA (la de Vita3K): VITA_COMPRESSED_WAD.arc, VITA_PATCH_WAD.arc...
    eboot.bin      el eboot DESCIFRADO (Vita3K «Decrypt All SELF» / cache/decrypted_selfs)   (o un eboot.elf en claro)
```

**¿Ya lo tienes en Vita3K?** La app busca MLB 15 instalado en Vita3K (`ux0/app/PCSA00511`) y su eboot descifrado
(«Decrypt All SELF», en `cache/decrypted_selfs/PCSA00511/`) y los usa tal cual, sin copiar los 4 GB. Si Vita3K
guarda sus datos en `Android/data`, Android no deja leerlos a otras apps: la portada de la app explica cómo moverlos.

**No hace falta PC.** La app hace el resto:
- Si el `eboot.bin` está en `ProjectBaseball/` (o dentro de `PCSA00511/`), lo convierte sola a `eboot.elf`.
  Si está en otra carpeta, toca **«Elegir eboot.bin»** en la portada.
- **La primera vez que tocas JUGAR, prepara el juego** («Preparando el juego»): traduce *tu* eboot a código para tu
  teléfono y lo compila con el clang/lld que lleva dentro. En un Galaxy S22 tarda unos **25 minutos**; solo se hace
  una vez (y otra vez si cambias de eboot, o si una versión nueva de la app lo necesita). No salgas de la app ni bloquees la pantalla.

El resultado (`libjuego.so`) es el código del juego: se queda en tu teléfono, **no se comparte ni se sube a ningún sitio.**

## Instalar y jugar

1. Descarga `ProjectBaseball-vX.Y.Z.apk` de [Releases](https://github.com/elpapolo200/Project-Baseball-Android/releases) e instálala.
2. Ábrela: pide el permiso **«Acceso a todos los archivos»** (para leer la carpeta `ProjectBaseball`).
3. Copia la carpeta `ProjectBaseball` al teléfono. En la portada de la app debe salir «Juego listo» o «Se preparará al tocar JUGAR».
4. Toca **JUGAR**. La primera vez se prepara el juego (unos minutos); después arranca directamente al menú
   principal, sin logos ni «pulsa START». El juego va a **30 FPS** por defecto;
   en Gráficos se puede poner en **Máximos (hasta 60)**, que calienta y gasta más.

**Actualizaciones:** desde la v0.3.0 la app avisa al abrirla si hay una versión nueva y la instala si aceptas. Para eso
consulta la lista de publicaciones de GitHub; no envía ningún dato tuyo.

**Menú:** *Gráficos* (perfiles Ahorro / Equilibrado / Calidad, resolución interna x1, x1,5 o x2, FPS, partido en 16:9 o en pantalla panorámica, público en las gradas,
suavizado y sombras), *Controles* (tamaño, opacidad y posición de los botones en pantalla), *Multijugador* y *Ajustes* (idioma español / English,
archivos del juego, valores por defecto y «Enviar informe» para avisar de un fallo).

**Durante el partido:** el engranaje de arriba (o Atrás) pausa el juego y abre Gráficos y Botones sin cerrarlo. En multijugador no hay pausa.

**Controles:** botones en pantalla (se ocultan con «◐»), pantalla táctil de la Vita tocando fuera de los botones,
o un mando Bluetooth. Para escribir nombres se abre el teclado del teléfono.

## Multijugador en la misma wifi (EXPERIMENTAL)

Dos teléfonos en la misma wifi, cada uno con su juego y **la misma versión de la app**:

1. Uno toca **Crear sala**; en pantalla sale su código (por ejemplo `0.8`).
2. El otro escribe ese código y toca **Unirse**.
3. Los dos entran a una **Exhibición**: el que crea la sala juega en casa.

Usa el modo de conexión directa por IP que trae el propio juego. Todavía en pruebas: el partido puede cortarse
o desincronizarse. Detalles técnicos en [docs/MULTIJUGADOR.md](docs/MULTIJUGADOR.md).

## Novedades

Las de cada versión están en [Releases](https://github.com/elpapolo200/Project-Baseball-Android/releases). Las
mediciones de rendimiento, en [docs/PLAN_OPTIMIZACION.md](docs/PLAN_OPTIMIZACION.md).

## Si algo falla

Si la app se cierra sola, al volver a abrirla enseña el último cierre para poder reportarlo.

En `ProjectBaseball/datos/` quedan `arranque.txt` (qué encontró, GPU, FPS) y `log.txt` (registro completo).

## Compilar

- JDK 17, Android SDK (API 34) y NDK, Gradle 8.7. Proyecto en `app/` (`gradlew assembleDebug`).
- `fuente/port/`: el código del port compartido con el PC (se trae con `fuente/sincronizar_desde_pc.ps1`).
- `fuente/android/`: lo propio de Android y `parches/aplicar.py` (parches solo de Android sobre `fuente/port`).
- Generador de `libjuego.so` dentro del teléfono: `fuente/llvm_host.cmd` y `fuente/llvm_android.cmd` compilan
  clang + lld (LLVM 19.1.7) para Android ARM64; `fuente/preparar_generador.ps1` los mete en la APK junto con
  armrecomp, `partir` y sus datos (`app/app/libs`, `assets/generador`).
- Notas de desarrollo: [docs/PLAN_ANDROID.md](docs/PLAN_ANDROID.md). Publicar una versión: [docs/PUBLICAR_VERSION.md](docs/PUBLICAR_VERSION.md).

## Licencia y créditos

GPL-2.0 (ver [LICENSE](LICENSE)). Usa código de **Vita3K** (traductor de shaders, GPL-2.0), **SDL2** (zlib),
**LibAtrac9** (MIT), **glslang** (BSD/Apache), **fmt** (MIT), **Swappy / Android Frame Pacing** (Apache 2.0) y
lleva **clang/lld de LLVM 19.1.7** (Apache 2.0 con excepción LLVM) para preparar el juego en el teléfono.

Proyecto de aficionados sin relación con Sony Interactive Entertainment, San Diego Studio ni MLB.
*MLB 15 The Show* es marca de sus respectivos dueños.

---

## English

Native Android port of **MLB 15 The Show** (PS Vita), sibling of the PC port. **No game content is included**:
you need your own copy (PCSA00511 **with the 1.01 update**; other eboot versions do not work). Put a `ProjectBaseball` folder in internal storage with your decrypted
`PCSA00511` folder and your decrypted `eboot.bin` (Vita3K "Decrypt All SELF"), or pick it with *Choose eboot.bin*.
If MLB 15 is installed in Vita3K, the app finds it and uses it in place. The game boots straight to the main menu
and runs at 30 FPS by default; the gear at the top (or Back) pauses it to change graphics and move or resize the buttons; *Maximum (up to 60)* in the options runs hotter. Since v0.3.0 the app tells you on launch
when a new version is available and installs it if you accept. Matches can optionally fill the screen (true widescreen),
and the phone keyboard opens to type player names.
No PC needed: the first time you tap PLAY the app translates *your* eboot for your phone with its built-in
clang/lld (~25 min on a Galaxy S22, once). Install the APK from Releases, grant "All files access", and tap PLAY.
The options screen has an English mode (Idioma / Language). LLVM (clang/lld): Apache 2.0 with LLVM exception.
Same-Wi-Fi multiplayer is **experimental**: one phone taps *Create room*, the other types the code and taps
*Join*, then both start an Exhibition. License: GPL-2.0.
