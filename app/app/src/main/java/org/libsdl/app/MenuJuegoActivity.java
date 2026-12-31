package org.libsdl.app;

import android.os.Bundle;

/* Menú dentro del juego (0.4.0): las mismas pantallas de Gráficos y Controles de OpcionesActivity, transparentes y
 * encima del partido, que espera en pausa. Lo abre ProjectBaseballActivity (engranaje de arriba o Atrás). */
public class MenuJuegoActivity extends OpcionesActivity {
    @Override protected boolean enJuego() { return true; }
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        if (!ProjectBaseballActivity.hayJuego()) finish();   /* Android recuperó el menú sin el juego */
    }
    @Override
    protected void onResume() { super.onResume(); if (!isFinishing()) ProjectBaseballActivity.pausa(true); }
    @Override
    protected void onDestroy() { super.onDestroy(); ProjectBaseballActivity.verMando(true); }
    @Override
    public void finish() { super.finish(); overridePendingTransition(0, 0); }
}
