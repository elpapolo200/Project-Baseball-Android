package org.libsdl.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;

/* Aviso de versión nueva: al abrir la app mira las publicaciones (releases) del repositorio de GitHub y, si hay una con número
 * mayor que la instalada y un .apk, pregunta. Si el jugador acepta, la descarga, comprueba tamaño y SHA-256, y abre el instalador
 * de Android (que vuelve a preguntar y exige la misma firma). Sin internet o con cualquier error al mirar, no dice nada.
 * No se envía ningún dato del jugador. Cómo publicar: docs/PUBLICAR_VERSION.md. */
final class Actualizacion {
    private static final String REPO = "elpapolo200/Project-Baseball-Android";
    private static final String LISTA = "https://api.github.com/repos/" + REPO + "/releases?per_page=10";
    private static final String DESCARGAS = "https://github.com/" + REPO + "/releases/download/";
    private static final String ACCION = "com.projectbaseball.app.INSTALACION";
    private static final int MUTABLE = 1 << 25;   /* PendingIntent.FLAG_MUTABLE (API 31) */

    private static boolean mirado;          /* una vez por arranque de la app */
    private static Actualizacion espera;    /* aceptada, a falta del permiso de instalar */

    private String version, url, sha, notas;
    private long bytes;
    private boolean en;
    private volatile boolean cancelada;

    private String t(String es, String ingl) { return en ? ingl : es; }

    /* Llamar al abrir la pantalla de opciones. */
    static void mirar(Activity a, boolean en) {
        if (mirado) return;
        mirado = true;
        new Thread(() -> {
            try {
                Actualizacion n = buscar(instalada(a));
                if (n == null) return;
                n.en = en;
                a.runOnUiThread(() -> { if (viva(a)) n.preguntar(a); });
            } catch (Throwable e) { android.util.Log.i("ProjectBaseball", "actualización: " + e); }
        }, "actualizacion").start();
    }

    /* Llamar al volver a la pantalla de opciones: sigue si venía de dar el permiso de instalar. */
    static void alVolver(Activity a) {
        Actualizacion n = espera;
        if (n == null) return;
        espera = null;
        if (a.getPackageManager().canRequestPackageInstalls()) n.descargar(a);
    }

    static String instalada(Context c) {
        try { return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName; } catch (Exception e) { return "0"; }
    }

    private static boolean viva(Activity a) { return !a.isFinishing() && !a.isDestroyed(); }

    /* «v0.10.0» > «0.9.2»: compara número a número. */
    static int comparar(String a, String b) {
        String[] x = a.replaceAll("^[^0-9]+", "").split("[^0-9]+"), y = b.replaceAll("^[^0-9]+", "").split("[^0-9]+");
        for (int i = 0; i < Math.max(x.length, y.length); i++) {
            long p = i < x.length && !x[i].isEmpty() ? Long.parseLong(x[i]) : 0, q = i < y.length && !y[i].isEmpty() ? Long.parseLong(y[i]) : 0;
            if (p != q) return p < q ? -1 : 1;
        }
        return 0;
    }

    private static HttpURLConnection abrir(String u) throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(u).openConnection();
        h.setConnectTimeout(8000); h.setReadTimeout(20000);
        h.setRequestProperty("User-Agent", "ProjectBaseball-Android");   /* GitHub pide uno; sin datos del jugador */
        if (h.getResponseCode() != 200) { int c = h.getResponseCode(); h.disconnect(); throw new Exception("HTTP " + c); }
        return h;
    }

    /* La publicación más nueva que la instalada, o null. La lista completa y no /latest: esa se salta las «pre-release». */
    private static Actualizacion buscar(String actual) throws Exception {
        HttpURLConnection h = abrir(LISTA);
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        try (InputStream in = h.getInputStream()) {
            byte[] b = new byte[1 << 14]; int n;
            while ((n = in.read(b)) > 0 && o.size() < 4 << 20) o.write(b, 0, n);
        } finally { h.disconnect(); }
        JSONArray l = new JSONArray(o.toString("UTF-8"));
        Actualizacion mejor = null;
        for (int i = 0; i < l.length(); i++) {
            JSONObject r = l.getJSONObject(i);
            String v = r.optString("tag_name");
            if (r.optBoolean("draft") || !v.matches("[vV]?[0-9]{1,6}(\\.[0-9]{1,6}){0,3}")) continue;
            if (comparar(v, actual) <= 0 || (mejor != null && comparar(v, mejor.version) <= 0)) continue;
            JSONArray as = r.optJSONArray("assets");
            for (int k = 0; as != null && k < as.length(); k++) {
                JSONObject x = as.getJSONObject(k);
                String u = x.optString("browser_download_url"), d = x.optString("digest");
                if (!x.optString("name").endsWith(".apk") || !u.startsWith(DESCARGAS)) continue;
                mejor = new Actualizacion();
                mejor.version = v.replaceAll("^[vV]", ""); mejor.url = u; mejor.bytes = x.optLong("size");
                mejor.sha = d.startsWith("sha256:") ? d.substring(7) : "";
                mejor.notas = resumen(r.isNull("body") ? "" : r.optString("body"));
                break;
            }
        }
        return mejor;
    }

    /* Primer párrafo de las notas, sin marcas de Markdown. */
    private static String resumen(String s) {
        for (String p : s.replace("\r", "").split("\n\\s*\n")) {
            p = p.trim();
            if (p.isEmpty() || p.startsWith("#") || p.startsWith("|") || p.startsWith("!") || p.startsWith("<")) continue;
            p = p.replaceAll("\\[([^\\]]*)\\]\\([^)]*\\)", "$1").replaceAll("[*`_]|(?m)^> ?", "");
            return p.length() > 400 ? p.substring(0, 400) + "…" : p;
        }
        return "";
    }

    private void preguntar(Activity a) {
        new AlertDialog.Builder(a)
            .setTitle(t("Hay una actualización: versión ", "Update available: version ") + version)
            .setMessage((notas.isEmpty() ? "" : notas + "\n\n")
                        + t("Tienes la ", "You have ") + instalada(a) + t(". La descarga son ", ". The download is ") + Math.max(1, bytes / 1000000) + " MB. "
                        + t("Tu juego, partidas y opciones se conservan.\n\n¿Quieres actualizar ahora?", "Your game, saves and settings are kept.\n\nUpdate now?"))
            .setPositiveButton(t("Actualizar", "Update"), (d, w) -> aceptar(a))
            .setNegativeButton(t("Ahora no", "Not now"), null)
            .show();
    }

    private void aceptar(Activity a) {
        if (a.getPackageManager().canRequestPackageInstalls()) { descargar(a); return; }
        new AlertDialog.Builder(a)
            .setTitle(t("Falta un permiso", "One permission needed"))
            .setMessage(t("Android pide que permitas a Project Baseball instalar su actualización. Activa el interruptor de la pantalla que se abre y vuelve atrás: la descarga empezará sola.",
                          "Android asks you to let Project Baseball install its update. Turn on the switch on the next screen and go back: the download will start by itself."))
            .setPositiveButton(t("Abrir ajustes", "Open settings"), (d, w) -> {
                espera = this;
                try { a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + a.getPackageName()))); }
                catch (Exception e) { espera = null; fallo(a, e.toString()); }
            })
            .setNegativeButton(t("Cancelar", "Cancel"), null)
            .show();
    }

    private void descargar(Activity a) {
        float px = a.getResources().getDisplayMetrics().density;
        LinearLayout caja = new LinearLayout(a);
        caja.setOrientation(LinearLayout.VERTICAL);
        caja.setPadding((int) (24 * px), (int) (16 * px), (int) (24 * px), (int) (8 * px));
        ProgressBar barra = new ProgressBar(a, null, android.R.attr.progressBarStyleHorizontal);
        barra.setMax(1000);
        TextView linea = new TextView(a);
        caja.addView(barra); caja.addView(linea);
        AlertDialog dlg = new AlertDialog.Builder(a)
            .setTitle(t("Descargando la versión ", "Downloading version ") + version)
            .setView(caja).setCancelable(false)
            .setNegativeButton(t("Cancelar", "Cancel"), (d, w) -> cancelada = true)
            .show();
        cancelada = false;
        new Thread(() -> {
            File f = new File(a.getCacheDir(), "actualizacion.apk");
            String error = null;
            try {
                bajar(a, f, barra, linea);
                if (!cancelada) { comprobar(a, f); instalar(a, f); }
            } catch (Throwable e) {
                error = e.getMessage() != null ? e.getMessage() : e.toString();
            } finally { f.delete(); }
            final String er = error;
            a.runOnUiThread(() -> {
                if (!viva(a)) return;
                try { dlg.dismiss(); } catch (Exception e) { }
                if (er != null && !cancelada) fallo(a, er);
            });
        }, "descarga").start();
    }

    private void bajar(Activity a, File f, ProgressBar barra, TextView linea) throws Exception {
        HttpURLConnection h = abrir(url);
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        long hecho = 0, aviso = 0;
        try (InputStream in = h.getInputStream(); OutputStream out = new FileOutputStream(f)) {
            byte[] b = new byte[1 << 16]; int n;
            while (!cancelada && (n = in.read(b)) > 0) {
                out.write(b, 0, n); md.update(b, 0, n); hecho += n;
                if (bytes > 0 && hecho > bytes) break;
                if (hecho - aviso > 500000 || hecho == bytes) {
                    aviso = hecho; final long x = hecho;
                    a.runOnUiThread(() -> { barra.setProgress((int) (x * 1000 / Math.max(1, bytes))); linea.setText(x / 1000000 + " / " + bytes / 1000000 + " MB"); });
                }
            }
        } finally { h.disconnect(); }
        if (cancelada) return;
        if (bytes > 0 && hecho != bytes) throw new Exception(t("la descarga se cortó", "the download was cut off"));
        StringBuilder s = new StringBuilder();
        for (byte x : md.digest()) s.append(String.format("%02x", x & 255));
        if (!sha.isEmpty() && !sha.equalsIgnoreCase(s.toString())) throw new Exception(t("la descarga llegó dañada", "the download is damaged"));
    }

    private void comprobar(Activity a, File f) throws Exception {
        PackageInfo n = a.getPackageManager().getPackageArchiveInfo(f.getPath(), 0);
        if (n == null || !a.getPackageName().equals(n.packageName)) throw new Exception(t("el archivo no es Project Baseball", "the file is not Project Baseball"));
        if (n.getLongVersionCode() < a.getPackageManager().getPackageInfo(a.getPackageName(), 0).getLongVersionCode())
            throw new Exception(t("esa versión es más antigua que la instalada", "that version is older than the installed one"));
    }

    private void instalar(Activity a, File f) throws Exception {
        PackageInstaller pi = a.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams p = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        p.setAppPackageName(a.getPackageName()); p.setSize(f.length());
        int id = pi.createSession(p);
        try (PackageInstaller.Session s = pi.openSession(id)) {
            try (InputStream in = new FileInputStream(f); OutputStream out = s.openWrite("base.apk", 0, f.length())) {
                byte[] b = new byte[1 << 16]; int n;
                while ((n = in.read(b)) > 0) out.write(b, 0, n);
                s.fsync(out);
            }
            Context app = a.getApplicationContext();
            BroadcastReceiver r = new BroadcastReceiver() {
                @Override public void onReceive(Context c, Intent i) {
                    int e = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
                    if (e == PackageInstaller.STATUS_PENDING_USER_ACTION) {   /* la ventana «¿Quieres actualizar esta app?» de Android */
                        Intent v = i.getParcelableExtra(Intent.EXTRA_INTENT);
                        if (v != null) try { (viva(a) ? a : c).startActivity(viva(a) ? v : v.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); } catch (Exception x) { fallo(a, x.toString()); }
                        return;
                    }
                    app.unregisterReceiver(this);
                    if (e != PackageInstaller.STATUS_SUCCESS && e != PackageInstaller.STATUS_FAILURE_ABORTED)
                        fallo(a, e == PackageInstaller.STATUS_FAILURE_CONFLICT ? t("la firma no coincide con la instalada", "the signature does not match the installed app")
                                 : e == PackageInstaller.STATUS_FAILURE_STORAGE ? t("no hay espacio en el teléfono", "not enough storage")
                                 : String.valueOf(i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)));
                }
            };
            IntentFilter fi = new IntentFilter(ACCION);
            if (Build.VERSION.SDK_INT >= 33) app.registerReceiver(r, fi, Context.RECEIVER_NOT_EXPORTED); else app.registerReceiver(r, fi);
            PendingIntent aviso = PendingIntent.getBroadcast(app, id, new Intent(ACCION).setPackage(app.getPackageName()),
                    PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? MUTABLE : 0));
            s.commit(aviso.getIntentSender());
        } catch (Exception e) { try { pi.abandonSession(id); } catch (Exception x) { } throw e; }
    }

    private void fallo(Activity a, String motivo) {
        if (!viva(a)) return;
        new AlertDialog.Builder(a)
            .setTitle(t("No se pudo actualizar", "Couldn't update"))
            .setMessage(motivo + t("\n\nPuedes seguir jugando con la versión que tienes, o descargarla desde la web.", "\n\nYou can keep playing with your version, or download it from the web."))
            .setPositiveButton(t("Abrir la web", "Open website"), (d, w) -> {
                try { a.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/" + REPO + "/releases"))); } catch (Exception e) { }
            })
            .setNegativeButton(t("Cerrar", "Close"), null)
            .show();
    }
}
