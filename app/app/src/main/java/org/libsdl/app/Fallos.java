package org.libsdl.app;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.app.ApplicationExitInfo;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/* Informe de cierres (2026-12-05): en otros móviles (p. ej. un Redmi Note 14) la app «no abría» y sin el
 * teléfono no había forma de saber por qué. Ahora:
 *  - los fallos de Java se guardan (ultimo_error.txt en la carpeta privada, y copia en ProjectBaseball/datos);
 *  - los fallos nativos, cuelgues (ANR) y cierres por falta de memoria se leen de Android
 *    (getHistoricalProcessExitReasons, Android 11+);
 *  - al abrir otra vez, la pantalla de opciones lo enseña con el teléfono, Android, chip y lo último de
 *    datos/arranque.txt, y un botón «Enviar» para mandarlo (Informe.java). */
final class Fallos {
    private static final String ARCHIVO = "ultimo_error.txt", PREFS = "fallos", VISTO = "visto";
    static final String ULTIMO = "ultimo", PREPARAR = "preparar";   /* textos guardados para «Enviar informe» */

    static void guardar(Context c, String clave, String s) {
        SharedPreferences.Editor e = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit();
        if (s == null) e.remove(clave); else e.putString(clave, s.length() > 2500 ? s.substring(0, 2500) + "\n(...)" : s);
        e.apply();
    }
    static String guardado(Context c, String clave) { return c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(clave, ""); }
    static String finalDe(File f, int lineas) {
        String[] ls = leer(f, 64 * 1024).split("\n");
        StringBuilder sb = new StringBuilder();
        for (int i = Math.max(0, ls.length - lineas); i < ls.length; i++) if (!ls[i].isEmpty()) sb.append(ls[i]).append("\n");
        return sb.toString();
    }

    static void instalar(Context c) {
        final Context app = c.getApplicationContext();
        final Thread.UncaughtExceptionHandler antes = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((t, e) -> {
            try {
                StringWriter sw = new StringWriter();
                e.printStackTrace(new PrintWriter(sw));
                String s = "Fallo de Java en el hilo «" + t.getName() + "» (" + fecha(System.currentTimeMillis()) + "):\n" + sw;
                escribir(new File(app.getFilesDir(), ARCHIVO), s);
                try { new File(Ini.CARPETA + "/datos").mkdirs(); escribir(new File(Ini.CARPETA + "/datos/error_app.txt"), s); } catch (Throwable ig) { }
            } catch (Throwable ig) { }
            if (antes != null) antes.uncaughtException(t, e);
        });
    }

    private static void escribir(File f, String s) throws Exception {
        try (FileOutputStream o = new FileOutputStream(f)) { o.write(s.getBytes(StandardCharsets.UTF_8)); }
    }
    private static String leer(File f, int max) {
        try (FileInputStream in = new FileInputStream(f)) {
            byte[] b = new byte[(int) Math.min(f.length(), max)];
            int n = in.read(b);
            return n > 0 ? new String(b, 0, n, StandardCharsets.UTF_8) : "";
        } catch (Exception e) { return ""; }
    }
    static String fecha(long ms) { return new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(new Date(ms)); }

    static String equipo() {
        String soc = Build.VERSION.SDK_INT >= 31 ? " | chip " + Build.SOC_MANUFACTURER + " " + Build.SOC_MODEL : " | placa " + Build.HARDWARE;
        return Build.MANUFACTURER + " " + Build.MODEL + " (" + Build.DEVICE + ") | Android " + Build.VERSION.RELEASE
               + " (API " + Build.VERSION.SDK_INT + ")" + soc + " | ABI " + String.join(",", Build.SUPPORTED_ABIS);
    }

    private static String motivo(int r, boolean en) {
        switch (r) {
            case ApplicationExitInfo.REASON_CRASH: return en ? "Java crash" : "fallo de Java";
            case ApplicationExitInfo.REASON_CRASH_NATIVE: return en ? "native crash (game / graphics driver)" : "fallo nativo (juego / driver gráfico)";
            case ApplicationExitInfo.REASON_ANR: return en ? "stopped responding (ANR)" : "se quedó colgada (ANR)";
            case ApplicationExitInfo.REASON_LOW_MEMORY: return en ? "closed by Android: low memory" : "Android la cerró por falta de memoria";
            case ApplicationExitInfo.REASON_INITIALIZATION_FAILURE: return en ? "failed to start" : "no pudo iniciarse";
            case ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE: return en ? "closed by Android: excessive resource use" : "Android la cerró por usar demasiados recursos";
            case ApplicationExitInfo.REASON_SIGNALED: return en ? "killed by a signal" : "cerrada por una señal del sistema";
            default: return null;   /* salida normal, la cerró el usuario, etc.: no se informa */
        }
    }

    /* Texto del último cierre anormal todavía no enseñado, o null. */
    static String pendiente(Context c, boolean en) {
        StringBuilder sb = new StringBuilder();
        long cuando = 0;
        File f = new File(c.getFilesDir(), ARCHIVO);
        if (f.exists()) { sb.append(leer(f, 6000)); cuando = f.lastModified(); f.delete(); }
        if (Build.VERSION.SDK_INT >= 30) {
            try {
                SharedPreferences p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
                long visto = p.getLong(VISTO, 0), nuevo = visto;
                ActivityManager am = (ActivityManager) c.getSystemService(Context.ACTIVITY_SERVICE);
                List<ApplicationExitInfo> l = am.getHistoricalProcessExitReasons(c.getPackageName(), 0, 5);
                for (ApplicationExitInfo x : l) {
                    if (x.getTimestamp() <= visto) continue;
                    nuevo = Math.max(nuevo, x.getTimestamp());
                    String m = motivo(x.getReason(), en);
                    if (m == null || sb.length() > 0) continue;   /* solo el más reciente */
                    sb.append(m).append(" — ").append(fecha(x.getTimestamp()));
                    if (x.getDescription() != null) sb.append("\n").append(x.getDescription());
                    if (x.getPss() > 0) sb.append(en ? "\nMemory used: " : "\nMemoria usada: ").append(x.getPss() / 1024).append(" MB");
                    cuando = x.getTimestamp();
                }
                p.edit().putLong(VISTO, nuevo).apply();
            } catch (Throwable ig) { }
        }
        if (sb.length() == 0) return null;
        guardar(c, ULTIMO, sb.toString());
        File fa = new File(Ini.CARPETA + "/datos/arranque.txt");
        /* solo si es de esa sesión (escrito en los 15 min antes del cierre): si no, confunde */
        String arr = cuando > 0 && fa.lastModified() <= cuando + 60000 && cuando - fa.lastModified() < 15 * 60000 ? leer(fa, 64 * 1024) : "";
        if (!arr.isEmpty()) {
            String[] ls = arr.split("\n");
            sb.append(en ? "\n\nLast lines of datos/arranque.txt:\n" : "\n\nÚltimas líneas de datos/arranque.txt:\n");
            for (int i = Math.max(0, ls.length - 12); i < ls.length; i++) sb.append(ls[i]).append("\n");
        }
        return (en ? "Phone: " : "Teléfono: ") + equipo() + "\n\n" + sb;
    }

    /* Enseña el último cierre (si lo hay) con un botón para enviarlo. */
    static void avisar(Activity a, boolean en) {
        String s;
        try { s = pendiente(a, en); } catch (Throwable e) { return; }
        if (s == null) return;
        final String texto = s;
        new AlertDialog.Builder(a)
            .setTitle(en ? "Project Baseball closed unexpectedly last time" : "Project Baseball se cerró la última vez")
            .setMessage(texto)
            .setPositiveButton(en ? "Send" : "Enviar", (d, w) -> Informe.ensenar(a, en, null))
            .setNegativeButton(en ? "Close" : "Cerrar", null)
            .show();
    }
}
