package org.libsdl.app;

import android.app.Application;

/* Se crea antes que cualquier pantalla: instala el registro de fallos (Fallos.java). */
public class App extends Application {
    @Override
    public void onCreate() {
        super.onCreate();
        Fallos.instalar(this);
    }
}
