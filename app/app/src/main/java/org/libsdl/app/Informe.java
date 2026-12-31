package org.libsdl.app;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.StatFs;
import android.text.InputType;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;

/* «Enviar informe» (0.4.0): lo que hace falta para entender un fallo en otro móvil. El jugador lo lee antes y lo manda él:
 * abre un aviso nuevo en GitHub ya escrito (lo publica allí con su cuenta) o lo comparte por donde quiera. La app no
 * envía nada por su cuenta. Sin nombre, partidas ni archivos; las IP se tapan. */
final class Informe {
    private static final String NUEVO = "https://github.com/elpapolo200/Project-Baseball-Android/issues/new";
    private static final int MAX_URL = 3800;   /* medido: con 5000 GitHub da error 500 a quien no ha iniciado sesión; con 4000 va bien */
    private static final String REGISTRO = "\n~ ";   /* separa los datos del registro de la última partida */

    private static String t(boolean en, String es, String ingl) { return en ? ingl : es; }

    /* Datos del teléfono, de la app y del último problema. `estado` = lo que dice la portada (o null). */
    static String datos(Context c, boolean en, String estado) {
        StringBuilder s = new StringBuilder();
        s.append("Project Baseball ").append(Actualizacion.instalada(c)).append("\n");
        s.append(t(en, "Teléfono: ", "Phone: ")).append(Fallos.equipo()).append("\n");
        try {
            ActivityManager.MemoryInfo m = new ActivityManager.MemoryInfo();
            ((ActivityManager) c.getSystemService(Context.ACTIVITY_SERVICE)).getMemoryInfo(m);
            s.append("RAM: ").append(m.totalMem >> 20).append(" MB (").append(t(en, "libre ", "free ")).append(m.availMem >> 20).append(" MB)");
            s.append(" | ").append(t(en, "espacio libre: ", "free storage: ")).append(new StatFs(c.getFilesDir().getPath()).getAvailableBytes() >> 20).append(" MB\n");
        } catch (Throwable e) { }
        try {
            Ini i = new Ini();
            s.append(t(en, "Opciones: ", "Options: "));
            String[][] k = { { "video", "resolucion" }, { "video", "media" }, { "android", "fps" }, { "video", "panoramico" }, { "video", "suavizado" },
                             { "video", "sombra_jugadores" }, { "video", "jugadores_alta" }, { "android", "publico" } };
            for (String[] x : k) s.append(x[1]).append("=").append(i.get(x[0], x[1], "-")).append(" ");
            s.append("\n");
        } catch (Throwable e) { }
        if (estado != null && !estado.isEmpty()) s.append(t(en, "Archivos: ", "Files: ")).append(estado.replace("\n", " / ")).append("\n");
        String p = Fallos.guardado(c, Fallos.PREPARAR), u = Fallos.guardado(c, Fallos.ULTIMO);
        if (!p.isEmpty()) s.append("\n").append(t(en, "Al preparar el juego: ", "While preparing the game: ")).append(p).append("\n");
        if (!u.isEmpty()) s.append("\n").append(t(en, "Último cierre: ", "Last crash: ")).append(u).append("\n");
        String arr = Fallos.finalDe(new File(Ini.CARPETA + "/datos/arranque.txt"), 14);
        if (!arr.isEmpty()) s.append(REGISTRO).append(t(en, "Última partida (arranque.txt):\n", "Last session (arranque.txt):\n")).append(arr);
        return tapa(s.toString()).trim();
    }
    static String tapa(String s) { return s.replaceAll("\\b\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}\\b", "x.x.x.x"); }

    /* Dirección del aviso nuevo; si no cabe, se quitan primero las líneas más viejas del registro y
     * después el final de los datos (lo primero es el teléfono, la versión y el error). */
    static String direccion(String version, String modelo, String que, String datos, String sinTexto) {
        String q = que.trim(), linea = q.split("\n")[0].trim();
        if (linea.length() > 70) linea = linea.substring(0, 70).trim() + "…";
        String tit = "[" + version + "] " + modelo + (linea.isEmpty() ? "" : ": " + linea);
        while (Uri.encode(q).length() > 1600) q = q.substring(0, q.length() * 9 / 10) + "…";
        String base = NUEVO + "?title=" + Uri.encode(tit) + "&body=";
        int k = datos.indexOf(REGISTRO);
        String cab = k < 0 ? datos : datos.substring(0, k);
        String[] reg = k < 0 ? new String[0] : datos.substring(k + 1).split("\n");   /* [0] = título del registro */
        for (int quita = 0; ; quita++) {
            StringBuilder d = new StringBuilder(cab);
            if (reg.length - quita > 1) {
                d.append("\n").append(reg[0]);
                for (int i = 1 + quita; i < reg.length; i++) d.append("\n").append(reg[i]);
            } else if (quita > reg.length) d.setLength(Math.max(0, cab.length() - (quita - reg.length) * 100));
            String u = base + Uri.encode((q.isEmpty() ? sinTexto : q) + "\n\n```\n" + d.toString().replace("```", "'''") + "\n```\n");
            if (u.length() <= MAX_URL || d.length() == 0) return u;
        }
    }

    static void ensenar(Activity a, boolean en, String estado) {
        final String datos = datos(a, en, estado);
        AlertDialog.Builder b = new AlertDialog.Builder(a);
        Context c = b.getContext();
        float d = a.getResources().getDisplayMetrics().density;
        LinearLayout v = new LinearLayout(c); v.setOrientation(LinearLayout.VERTICAL); v.setFocusableInTouchMode(true);   /* así no salta el teclado ni se baja solo */
        v.setPadding((int) (22 * d), (int) (6 * d), (int) (22 * d), 0);
        final EditText e = new EditText(c);
        e.setHint(t(en, "¿Qué pasó? Por ejemplo: se cierra al empezar el partido", "What happened? For example: it closes when the game starts"));
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        e.setTextSize(15); e.setMaxLines(4);
        v.addView(e);
        TextView n = new TextView(c); n.setTextSize(13); n.setPadding(0, (int) (6 * d), 0, (int) (8 * d));
        n.setText(t(en, "Se enviará lo que escribas y los datos de abajo. No lleva tu nombre, partidas ni archivos. En GitHub lo ve todo el mundo y hace falta una cuenta.",
                        "This sends what you type plus the details below. It has no name, saves or files. On GitHub everyone can see it, and you need an account."));
        v.addView(n);
        TextView x = new TextView(c); x.setText(datos); x.setTextSize(11); x.setTypeface(android.graphics.Typeface.MONOSPACE);
        v.addView(x);
        ScrollView sv = new ScrollView(c); sv.addView(v);
        b.setTitle(t(en, "Enviar informe", "Send report")).setView(sv)
         .setPositiveButton(t(en, "Abrir GitHub", "Open GitHub"), (q, w) -> {
             String u = direccion("v" + Actualizacion.instalada(a), android.os.Build.MODEL, e.getText().toString(), datos, t(en, "(Escribe aquí qué pasó)", "(Write here what happened)"));
             android.util.Log.i("ProjectBaseball", "informe: dirección de " + u.length() + " letras");
             try { a.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(u))); }
             catch (Exception ex) { Toast.makeText(a, t(en, "No hay navegador para abrir GitHub: usa «Compartir»", "No browser to open GitHub: use \"Share\""), Toast.LENGTH_LONG).show(); }
         })
         .setNeutralButton(t(en, "Compartir", "Share"), (q, w) -> {
             Intent i = new Intent(Intent.ACTION_SEND); i.setType("text/plain");
             i.putExtra(Intent.EXTRA_SUBJECT, t(en, "Project Baseball: informe", "Project Baseball: report"));
             i.putExtra(Intent.EXTRA_TEXT, (e.getText().toString().trim() + "\n\n" + datos).trim());
             try { a.startActivity(Intent.createChooser(i, t(en, "Enviar informe", "Send report"))); } catch (Exception ex) { }
         })
         .setNegativeButton(t(en, "Cancelar", "Cancel"), null).show();
    }
}
