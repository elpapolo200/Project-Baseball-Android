# Publicar una versión nueva (y que la app avise)

Desde la 0.3.0, al abrir la app se mira la lista de publicaciones (releases) de GitHub. Si hay una con número mayor que la
instalada, pregunta «¿Quieres actualizar ahora?», la descarga, comprueba tamaño y SHA-256 y abre el instalador de Android.
Código: `app/app/src/main/java/org/libsdl/app/Actualizacion.java`.

## Pasos

1. En `app/app/build.gradle` subir **los dos** números: `versionCode` (3, 4, 5...) y `versionName` ("0.3.0", "0.4.0"...).
   Si cambia el generador o lo que `libjuego.so` usa de `libmain.so`, subir también `GENERADOR` en `PreparacionActivity.java`
   (obliga a todos a preparar otra vez el juego, ~25 min). Si no cambia, no tocarlo.
2. Compilar **con la misma clave de firma** de siempre. Con otra, Android rechaza la actualización.
3. Crear la publicación en GitHub con la etiqueta `v` + versionName exacto (`v0.4.0`) y adjuntar **un** archivo `.apk`.
4. El **primer párrafo** de las notas es lo que ve el jugador en el aviso (hasta 400 letras; se saltan títulos, tablas e imágenes).
5. Publicarla. Los borradores no avisan; las «pre-release» sí.

## A tener en cuenta

- Las versiones 0.1.0 y 0.2.0 no llevan el aviso: quien las tenga debe instalar a mano la primera que lo lleve.
- La primera vez Android pide permitir a la app instalar actualizaciones; es normal.
- Si la etiqueta es mayor que el versionName del APK, la app seguirá avisando después de actualizar.
- Sin internet, o si GitHub no responde, no sale nada y se juega igual. «Ahora no» vuelve a preguntar la próxima vez que se abra.
- **Guardar una copia de la clave de firma** (`.android/debug.keystore` en la carpeta de usuario del PC), fuera del repositorio.
  Si se pierde, nadie podrá actualizar sin desinstalar.
