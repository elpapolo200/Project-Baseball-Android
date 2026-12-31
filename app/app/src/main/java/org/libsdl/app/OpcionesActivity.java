package org.libsdl.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.res.ColorStateList;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.LayerDrawable;
import android.graphics.drawable.StateListDrawable;
import android.text.SpannableString;
import android.text.style.ForegroundColorSpan;
import android.view.DisplayCutout;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.Settings;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.text.InputType;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileInputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.util.Collections;

/* Menú antes de jugar (diseño nuevo, 2026-12-23): portada con JUGAR y cuatro apartados (Gráficos, Controles,
 * Multijugador y Ajustes). Lo guarda en ProjectBaseball.ini y abre el juego (ProjectBaseballActivity).
 * Hecho con vistas en código: sin XML (solo los iconos y la portada van en res). */
public class OpcionesActivity extends Activity {
    private static final int FONDO = 0xFF05122F, PANEL = 0xFF0D2150, PANEL2 = 0xFF1A356F, TEXTO = 0xFFEFF4FF, GRIS = 0xFFA3B5DD,
                             LINEA = 0xFF16305F, ACENTO = 0xFF2F7BFF, ROJO = 0xFFD3202A, OK = 0xFF5FD39A, MAL = 0xFFFF8A8A, AVISO = 0xFFFFC55C;
    private static final int INICIO = 0, GRAFICOS = 1, CONTROLES = 2, MULTI = 3, AJUSTES = 4, EDITOR = 5;
    private int pagina = INICIO;
    private Ini ini;
    private TextView nota;                       /* frase de ayuda de Gráficos: la de la última opción tocada */
    private boolean cambios;                     /* hay opciones sin guardar */
    /* Con el juego abierto (MenuJuegoActivity): fondo transparente, solo Gráficos y Controles, y todo se aplica al tocarlo. */
    protected boolean enJuego() { return false; }
    private FrameLayout raizJuego;
    private final Runnable aplica = () -> { if (cambios) guardar(); };
    private final Runnable velo = () -> { if (raizJuego != null) raizJuego.setBackgroundColor(VELO); };
    private static final int VELO = 0xE005122F, VELO_CLARO = 0x5005122F;
    private void cambio() {
        cambios = true;
        if (!enJuego()) return;
        View d = getWindow().getDecorView();
        d.removeCallbacks(aplica); d.postDelayed(aplica, 120);
        if (raizJuego != null && pagina == GRAFICOS) {   /* se aclara un momento para ver el efecto en el juego */
            raizJuego.setBackgroundColor(VELO_CLARO); d.removeCallbacks(velo); d.postDelayed(velo, 1600);
        }
    }
    /* resultado de comprobar() */
    private boolean todoBien, porPreparar, faltaEboot, ebootMalo;
    private String textoEstado = "";
    /* valores */
    private int res, fps, tamBotones, opacidad, publico, pano;
    private boolean verFps, verTemp, suavizado, sombras, jugAlta, botones;
    private static boolean en;   /* textos en inglés ([android] idioma=en) */
    private static final int ELEGIR_EBOOT = 7;

    /* eboot.bin elegido: convertirlo a ProjectBaseball/eboot.elf (o copiarlo si ya es un ELF) */
    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != ELEGIR_EBOOT || res != RESULT_OK || data == null || data.getData() == null) return;
        String e;
        try (java.io.InputStream in = getContentResolver().openInputStream(data.getData())) {
            new File(Ini.CARPETA).mkdirs();
            e = Eboot.aElf(Eboot.leer(in), new File(Ini.CARPETA + "/eboot.elf"), en);
        } catch (Exception ex) { e = ex.toString(); }
        Toast.makeText(this, e == null ? t("eboot listo", "eboot ready") : e, Toast.LENGTH_LONG).show();
        construir();
    }

    /* Idioma de la app: [android] idioma = es (por defecto) / en (Ajustes > Idioma). */
    static boolean ingles(Ini ini) {
        return ini.get("android", "idioma", "es").equals("en");
    }
    private static String t(String es, String ingl) { return en ? ingl : es; }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        if (!enJuego() && ProjectBaseballActivity.hayJuego()) { finish(); return; }   /* se tocó el icono con el juego abierto: se vuelve a él */
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().getDecorView().setBackgroundColor(enJuego() ? Color.TRANSPARENT : FONDO);
        if (enJuego()) pagina = GRAFICOS;
        WindowManager.LayoutParams a = getWindow().getAttributes();
        a.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        getWindow().setAttributes(a);
        if (b != null) pagina = b.getInt("pagina", INICIO);
        if (enJuego()) return;
        try { en = ingles(new Ini()); Fallos.avisar(this, en); } catch (Throwable e) { }   /* último cierre anormal, si lo hubo */
        Actualizacion.mirar(this, en);   /* ¿hay versión nueva en GitHub? */
    }
    @Override
    protected void onSaveInstanceState(Bundle b) { super.onSaveInstanceState(b); b.putInt("pagina", pagina); }

    @Override
    protected void onResume() {
        super.onResume();
        if (isFinishing()) return;
        if (pagina == EDITOR && ini != null) return;   /* no perder lo que se está colocando */
        if (enJuego()) { construir(); return; }
        Vita3K.olvidar();   /* al volver (p. ej. de Vita3K tras «Decrypt All SELF») se busca otra vez */
        construir();   /* al volver de dar el permiso se relee todo */
        Actualizacion.alVolver(this);
    }
    @Override
    protected void onPause() { if (ini != null) guardarSiHace(); super.onPause(); }

    @Override
    public void onWindowFocusChanged(boolean f) { super.onWindowFocusChanged(f); if (f) pantallaCompleta(); }
    private void pantallaCompleta() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }
    @Override
    public void onBackPressed() {
        if (pagina == EDITOR) salirEditor();
        else if (enJuego()) { guardarSiHace(); finish(); }
        else if (pagina != INICIO) ir(INICIO); else super.onBackPressed();
    }

    private boolean permiso() {
        return Build.VERSION.SDK_INT < 30 || Environment.isExternalStorageManager();
    }
    private void pedirPermiso() {
        if (Build.VERSION.SDK_INT >= 30) {
            try {
                Intent i = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION);
                i.setData(Uri.parse("package:" + getPackageName()));
                startActivity(i);
            } catch (Exception e) {
                startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
            }
        } else {
            requestPermissions(new String[] { "android.permission.READ_EXTERNAL_STORAGE", "android.permission.WRITE_EXTERNAL_STORAGE" }, 1);
        }
    }
    @Override
    public void onRequestPermissionsResult(int c, String[] p, int[] r) { construir(); }

    /* ---- valores ---- */
    private void cargar() {
        ini = new Ini();
        en = ingles(ini);
        /* segmento: 0 = x1, 1 = x1,5 ([video] media=1), 2 = x2 */
        res = ini.getInt("video", "resolucion", 1) >= 2 ? 2 : (ini.getInt("video", "media", 0) != 0 ? 1 : 0);
        fps = ini.getInt("android", "fps", 30) >= 50 ? 60 : 30;
        verFps = ini.getInt("video", "mostrar_fps", 0) != 0;
        verTemp = ini.getInt("video", "mostrar_temp", 1) != 0;
        pano = ini.getInt("video", "panoramico", 0) != 0 ? 1 : 0;
        suavizado = ini.getInt("video", "suavizado", 1) != 0;
        sombras = ini.getInt("video", "sombra_jugadores", 1) != 0;
        jugAlta = ini.getInt("video", "jugadores_alta", 1) != 0;
        /* segmento: 0 = sin público, 1 = cartón ([android] publico=2; el 3 «reducido» solo a mano, se muestra como cartón), 2 = completo (publico=1) */
        { int p = ini.getInt("android", "publico", 0); publico = p == 2 || p == 3 ? 1 : p == 1 ? 2 : 0; }
        botones = ini.getInt("pantalla_tactil", "botones", 1) != 0;
        tamBotones = clamp(ini.getInt("pantalla_tactil", "tamano", 100), 70, 140);
        opacidad = clamp(ini.getInt("pantalla_tactil", "opacidad", 80), 20, 100);
        cambios = false;
    }
    private void construir() { cargar(); if (!enJuego()) comprobar(); pintar(); }
    private void ir(int p) { guardarSiHace(); pagina = p; pintar(); }
    private void guardarSiHace() { if (cambios && permiso()) guardar(); }

    /* ---- piezas ---- */
    private int dp(float v) { return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics())); }
    private static LinearLayout.LayoutParams lp(int w, int h, float peso) { return new LinearLayout.LayoutParams(w, h, peso); }
    private static final int LLENO = ViewGroup.LayoutParams.MATCH_PARENT, JUSTO = ViewGroup.LayoutParams.WRAP_CONTENT;
    private GradientDrawable fondo(int color, float radio) {
        GradientDrawable g = new GradientDrawable(); g.setColor(color); g.setCornerRadius(dp(radio)); return g;
    }
    /* fondo de algo que se toca: más claro al pulsar y con borde blanco si se llega con un mando */
    private Drawable tocable(int color, int pulsado, float radio) {
        StateListDrawable s = new StateListDrawable();
        GradientDrawable foco = fondo(color, radio); foco.setStroke(dp(2), Color.WHITE);
        s.addState(new int[] { android.R.attr.state_pressed }, fondo(pulsado, radio));
        s.addState(new int[] { android.R.attr.state_focused }, foco);
        s.addState(new int[0], fondo(color, radio));
        return s;
    }
    private static Typeface letra(boolean estrecha, int peso, boolean cursiva) {
        return Typeface.create(Typeface.create(estrecha ? "sans-serif-condensed" : "sans-serif", Typeface.NORMAL), peso, cursiva);
    }
    private TextView texto(String s, float sp, int color, int peso) {
        TextView t = new TextView(this); t.setText(s); t.setTextSize(sp); t.setTextColor(color); t.setTypeface(letra(false, peso, false));
        return t;
    }
    private TextView titulo(String s, float sp, boolean cursiva) {
        TextView t = texto(s, sp, TEXTO, 400); t.setTypeface(letra(true, 800, cursiva)); t.setIncludeFontPadding(false);
        return t;
    }
    private LinearLayout caja(int orientacion) { LinearLayout l = new LinearLayout(this); l.setOrientation(orientacion); return l; }
    private ImageView icono(int id, int color) {
        ImageView i = new ImageView(this); i.setImageResource(id); i.setColorFilter(color); return i;
    }
    private Button boton(String s, int color, int pulsado, View.OnClickListener f) {
        Button b = new Button(this);
        b.setText(s); b.setAllCaps(false); b.setTextSize(15); b.setTextColor(Color.WHITE); b.setTypeface(letra(false, 600, false));
        b.setBackground(tocable(color, pulsado, 10)); b.setStateListAnimator(null);
        b.setMinHeight(0); b.setMinimumHeight(0); b.setPadding(dp(18), 0, dp(18), 0);
        b.setOnClickListener(f);
        return b;
    }
    private View botonJugar(float sp, int icono) {
        LinearLayout l = caja(LinearLayout.HORIZONTAL); l.setGravity(Gravity.CENTER);
        l.setBackground(tocable(ROJO, 0xFFA9161F, 12)); l.setPadding(dp(20), 0, dp(20), 0);
        l.setClickable(true); l.setFocusable(true); l.setOnClickListener(v -> empezar());
        l.setContentDescription(t("Jugar", "Play"));
        LinearLayout.LayoutParams li = lp(dp(icono), dp(icono), 0); li.rightMargin = dp(icono * 0.55f);
        l.addView(icono(R.drawable.ic_jugar, Color.WHITE), li);
        l.addView(titulo(t("JUGAR", "PLAY"), sp, false));
        return l;
    }

    /* ---- pantallas ---- */
    private void pintar() {
        nota = null; perfiles = null;
        FrameLayout raiz = new FrameLayout(this); raiz.setBackgroundColor(enJuego() ? VELO : FONDO);
        raizJuego = enJuego() ? raiz : null;
        if (enJuego()) ProjectBaseballActivity.verMando(false);   /* los botones de verdad estorban detrás; vuelven al cerrar */
        if (pagina == INICIO) inicio(raiz);
        else if (pagina == EDITOR) editor(raiz);
        else {
            LinearLayout v = caja(LinearLayout.VERTICAL);
            v.addView(cabecera(), lp(LLENO, dp(60), 0));
            ScrollView sv = new ScrollView(this); sv.setFillViewport(true); sv.setVerticalScrollBarEnabled(false);
            LinearLayout c = caja(LinearLayout.VERTICAL); c.setPadding(0, dp(6), 0, dp(12));
            sv.addView(c, new ViewGroup.LayoutParams(LLENO, JUSTO));
            v.addView(sv, lp(LLENO, 0, 1));
            if (pagina == GRAFICOS) graficos(c, v); else if (pagina == CONTROLES) controles(c); else if (pagina == MULTI) multi(c); else ajustes(c);
            raiz.addView(v, new FrameLayout.LayoutParams(LLENO, LLENO));
            margenes(v, 0);
        }
        setContentView(raiz);
        pantallaCompleta();
    }
    /* 32 dp a los lados, o más si la cámara de la pantalla lo pide */
    private void margenes(View v, int arriba) {
        v.setPadding(dp(32), dp(arriba), dp(32), dp(arriba));
        v.setOnApplyWindowInsetsListener((x, in) -> {
            DisplayCutout k = in.getDisplayCutout();
            x.setPadding(Math.max(dp(32), k == null ? 0 : k.getSafeInsetLeft() + dp(4)), dp(arriba), Math.max(dp(32), k == null ? 0 : k.getSafeInsetRight() + dp(4)), dp(arriba));
            return in;
        });
    }

    private void inicio(FrameLayout raiz) {
        android.graphics.Point pt = new android.graphics.Point(); getWindowManager().getDefaultDisplay().getRealSize(pt);
        int ancho = Math.max(pt.x, pt.y), alto = Math.min(pt.x, pt.y), arte = Math.min(alto, Math.round(ancho * 0.47f));
        ImageView im = new ImageView(this); im.setImageResource(R.drawable.portada); im.setScaleType(ImageView.ScaleType.FIT_CENTER);
        raiz.addView(im, new FrameLayout.LayoutParams(arte, LLENO, Gravity.RIGHT));
        View velo = new View(this);   /* la portada se funde con el fondo por la izquierda */
        velo.setBackground(new GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT, new int[] { FONDO, FONDO & 0x00FFFFFF }));
        FrameLayout.LayoutParams lv = new FrameLayout.LayoutParams(arte / 6, LLENO, Gravity.RIGHT); lv.rightMargin = arte - arte / 6;
        raiz.addView(velo, lv);
        if (arte < alto) for (int k = 0; k < 2; k++) {   /* pantallas menos alargadas: la portada entera, fundida también arriba y abajo */
            View x = new View(this);
            x.setBackground(new GradientDrawable(k == 0 ? GradientDrawable.Orientation.TOP_BOTTOM : GradientDrawable.Orientation.BOTTOM_TOP, new int[] { FONDO, FONDO & 0x00FFFFFF }));
            FrameLayout.LayoutParams l = new FrameLayout.LayoutParams(arte, arte / 9, Gravity.RIGHT | (k == 0 ? Gravity.TOP : Gravity.BOTTOM));
            l.topMargin = l.bottomMargin = (alto - arte) / 2; raiz.addView(x, l);
        }

        LinearLayout v = caja(LinearLayout.VERTICAL);
        FrameLayout marco = new FrameLayout(this);
        marco.addView(v, new FrameLayout.LayoutParams(LLENO, LLENO));
        FrameLayout.LayoutParams lm = new FrameLayout.LayoutParams(LLENO, LLENO); lm.rightMargin = arte - dp(20);
        raiz.addView(marco, lm);
        margenes(marco, alto < dp(360) ? 14 : 26);

        LinearLayout est = caja(LinearLayout.HORIZONTAL); est.setGravity(Gravity.CENTER_VERTICAL);
        int col = !todoBien ? MAL : porPreparar ? AVISO : OK;
        LinearLayout.LayoutParams li = lp(dp(18), dp(18), 0); li.rightMargin = dp(7);
        est.addView(icono(todoBien && !porPreparar ? R.drawable.ic_bien : R.drawable.ic_mal, col), li);
        TextView te = texto(!permiso() ? t("Falta un permiso", "Permission needed") : ebootMalo ? t("El eboot no es de la versión 1.01", "The eboot is not version 1.01")
                            : !todoBien ? t("Faltan archivos del juego", "Game files missing")
                            : porPreparar ? t("Se preparará al tocar JUGAR", "Will be prepared when you tap PLAY") : t("Juego listo", "Game ready"), 13, col, 600);
        est.addView(te);
        TextView ve = texto(t("Versión ", "Version ") + Actualizacion.instalada(this), 13, GRIS, 400); ve.setPadding(dp(10), 0, 0, 0);
        est.addView(ve);
        v.addView(est);

        if (todoBien) {
            TextView h = titulo("MLB 15 The Show", 40, true); h.setMaxLines(1);
            h.setAutoSizeTextTypeUniformWithConfiguration(24, 40, 1, TypedValue.COMPLEX_UNIT_SP);
            LinearLayout.LayoutParams lh = lp(LLENO, dp(48), 0); lh.topMargin = dp(16); h.setGravity(Gravity.CENTER_VERTICAL);
            v.addView(h, lh);
            TextView s = texto(t("Port nativo para Android", "Native Android port"), 15, GRIS, 400);
            v.addView(s);
        } else {
            ScrollView sv = new ScrollView(this);
            LinearLayout d = caja(LinearLayout.VERTICAL);
            TextView x = texto(textoEstado, 13, TEXTO, 400); x.setLineSpacing(dp(2), 1); d.addView(x);
            if (faltaEboot && permiso()) { LinearLayout.LayoutParams l = lp(JUSTO, dp(38), 0); l.topMargin = dp(8); d.addView(botonEboot(), l); }
            sv.addView(d);
            LinearLayout.LayoutParams l = lp(LLENO, 0, 1); l.topMargin = dp(10);
            v.addView(sv, l);
        }
        LinearLayout.LayoutParams lj = lp(LLENO, dp(todoBien ? 66 : 54), 0); lj.topMargin = dp(todoBien ? 20 : 10);
        View j = botonJugar(todoBien ? 27 : 23, todoBien ? 22 : 18);
        v.addView(j, lj);
        if (todoBien) v.addView(new View(this), lp(LLENO, 0, 1));

        LinearLayout f = caja(LinearLayout.HORIZONTAL);
        String[] n = { t("Gráficos", "Graphics"), t("Controles", "Controls"), t("Multijugador", "Multiplayer"), t("Ajustes", "Settings") };
        int[] ic = { R.drawable.ic_graficos, R.drawable.ic_controles, R.drawable.ic_multi, R.drawable.ic_ajustes };
        for (int i = 0; i < 4; i++) {
            final int k = i + 1;
            LinearLayout c = caja(LinearLayout.VERTICAL); c.setGravity(Gravity.CENTER); c.setBackground(tocable(PANEL, PANEL2, 12));
            c.setClickable(true); c.setFocusable(true); c.setOnClickListener(x -> ir(k)); c.setContentDescription(n[i]);
            c.addView(icono(ic[i], 0xFF8FB8FF), lp(dp(24), dp(24), 0));
            TextView x = texto(n[i], 14, TEXTO, 500); x.setMaxLines(1); x.setGravity(Gravity.CENTER);
            x.setAutoSizeTextTypeUniformWithConfiguration(8, ancho < dp(760) ? 11 : 14, 1, TypedValue.COMPLEX_UNIT_SP);
            LinearLayout.LayoutParams lx = lp(LLENO, dp(20), 0); lx.topMargin = dp(8); lx.leftMargin = lx.rightMargin = dp(4);
            c.addView(x, lx);
            LinearLayout.LayoutParams l = lp(0, dp(todoBien ? 80 : 72), 1); if (i > 0) l.leftMargin = dp(8);
            f.addView(c, l);
        }
        LinearLayout.LayoutParams lf = lp(LLENO, JUSTO, 0); lf.topMargin = dp(10);
        v.addView(f, lf);
    }

    private View cabecera() {
        LinearLayout h = caja(LinearLayout.HORIZONTAL); h.setGravity(Gravity.CENTER_VERTICAL);
        if (enJuego()) {
            LinearLayout.LayoutParams ls = lp(dp(260), JUSTO, 0);
            View s = segmento(new String[] { t("Gráficos", "Graphics"), t("Botones", "Buttons") }, pagina == CONTROLES ? 1 : 0, null, null);
            for (int i = 0; i < 2; i++) { final int k = i == 0 ? GRAFICOS : CONTROLES; ((ViewGroup) s).getChildAt(i).setOnClickListener(v -> ir(k)); }
            h.addView(s, ls);
            h.addView(new View(this), lp(0, 1, 1));
            LinearLayout.LayoutParams lx = lp(JUSTO, dp(40), 0); lx.rightMargin = dp(10);
            h.addView(boton(t("Salir del juego", "Quit game"), PANEL2, 0xFF26478F, v -> new AlertDialog.Builder(this)
                .setMessage(t("¿Salir del juego? Se pierde lo que no hayas guardado.", "Quit the game? Anything you haven't saved will be lost."))
                .setNegativeButton(t("Cancelar", "Cancel"), null)
                .setPositiveButton(t("Salir", "Quit"), (q, w) -> { guardarSiHace(); finish(); ProjectBaseballActivity.salir(); }).show()), lx);
            Button sg = boton(t("Seguir jugando", "Resume"), ROJO, 0xFFA9161F, v -> { guardarSiHace(); finish(); });
            h.addView(sg, lp(JUSTO, dp(40), 0));
            return h;
        }
        ImageView atras = icono(R.drawable.ic_volver, TEXTO); atras.setPadding(dp(10), dp(10), dp(10), dp(10));
        atras.setBackground(tocable(FONDO, PANEL, 12)); atras.setClickable(true); atras.setFocusable(true);
        atras.setContentDescription(t("Volver", "Back")); atras.setOnClickListener(v -> ir(INICIO));
        LinearLayout.LayoutParams la = lp(dp(44), dp(44), 0); la.leftMargin = -dp(12); la.rightMargin = dp(8);
        h.addView(atras, la);
        String s = pagina == GRAFICOS ? t("Gráficos", "Graphics") : pagina == CONTROLES ? t("Controles", "Controls") : pagina == MULTI ? t("Multijugador", "Multiplayer") : t("Ajustes", "Settings");
        h.addView(titulo(s, 23, false), lp(0, JUSTO, 1));
        if (pagina != MULTI) h.addView(botonJugar(17, 14), lp(JUSTO, dp(40), 0));   /* en Multijugador se empieza con Crear sala o Unirse */
        return h;
    }

    /* Perfiles de un toque (0.4.0). No tocan la pantalla (16:9 / panorámica) ni los avisos de FPS y temperatura.
     * { resolución, suavizado, sombras, jugadores en alta, público }; los tres a 30 FPS. Equilibrado = como viene de fábrica. */
    private static final int[][] PERFIL = { { 0, 0, 0, 0, 0 }, { 1, 1, 1, 1, 0 }, { 2, 1, 1, 1, 1 } };
    private Button[] perfiles;
    private int perfil() {
        for (int i = 0; i < PERFIL.length; i++) {
            int[] p = PERFIL[i];
            if (fps == 30 && res == p[0] && suavizado == (p[1] != 0) && sombras == (p[2] != 0) && jugAlta == (p[3] != 0) && publico == p[4]) return i;
        }
        return -1;   /* a tu gusto: ninguno marcado */
    }
    private void ponPerfil(int i) {
        int[] p = PERFIL[i];
        res = p[0]; suavizado = p[1] != 0; sombras = p[2] != 0; jugAlta = p[3] != 0; publico = p[4]; fps = 30;
        cambio();
        pintar();
        explica(i == 0 ? t("Ahorro: lo más fresco y lo que menos batería gasta. x1, sin suavizado, sin sombras y 30 FPS.", "Saver: coolest and easiest on the battery. x1, no smoothing, no shadows, 30 FPS.")
              : i == 1 ? t("Equilibrado: buena imagen sin calentar de más. Es como viene la app.", "Balanced: good image without too much heat. This is how the app comes.")
                       : t("Calidad: la imagen más nítida y público de cartón, a 30 FPS. Calienta más.", "Quality: the sharpest image with a cardboard crowd, at 30 FPS. Runs hotter."));
    }
    private void marcaPerfil() { if (perfiles != null) { int k = perfil(); for (int i = 0; i < perfiles.length; i++) pinta(perfiles[i], i == k); } }

    private void graficos(LinearLayout c, LinearLayout fuera) {
        LinearLayout fp = caja(LinearLayout.HORIZONTAL); fp.setGravity(Gravity.CENTER_VERTICAL);
        fp.addView(texto(t("Perfil", "Preset"), 15, TEXTO, 600), lp(dp(100), JUSTO, 0));
        LinearLayout sp = (LinearLayout) segmento(new String[] { t("Ahorro", "Saver"), t("Equilibrado", "Balanced"), t("Calidad", "Quality") }, perfil(), this::ponPerfil, null);
        perfiles = new Button[sp.getChildCount()];
        for (int i = 0; i < perfiles.length; i++) perfiles[i] = (Button) sp.getChildAt(i);
        fp.addView(sp, lp(0, JUSTO, 1));
        LinearLayout.LayoutParams lf = lp(LLENO, dp(50), 0); lf.bottomMargin = dp(4);
        c.addView(fp, lf);
        LinearLayout cols = caja(LinearLayout.HORIZONTAL), a = caja(LinearLayout.VERTICAL), b = caja(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams la = lp(0, JUSTO, 59); la.rightMargin = dp(36);
        cols.addView(a, la); cols.addView(b, lp(0, JUSTO, 41));
        c.addView(cols);
        a.addView(opcion(t("Resolución", "Resolution"), new String[] { "x1", t("x1,5", "x1.5"), "x2" }, res, i -> res = i,
            t("x1 se ve como en la Vita y calienta menos. x2 es la más nítida, pero la que más calienta.", "x1 looks like the Vita and runs cooler. x2 is the sharpest, but also the hottest.")));
        a.addView(opcion("FPS", new String[] { "30", t("Máximos", "Maximum") }, fps == 60 ? 1 : 0, i -> fps = i == 1 ? 60 : 30,
            t("30 va más fresco y gasta menos batería. Máximos da todos los que pueda el teléfono, hasta 60, y calienta más.", "30 runs cooler and saves battery. Maximum gives as many as the phone can, up to 60, and runs hotter.")));
        a.addView(opcion(t("Pantalla", "Screen"), new String[] { "16:9", t("Panorámica", "Widescreen") }, pano, i -> pano = i,
            t("Panorámica llena la pantalla durante el partido y enseña más campo a los lados, sin estirar. Los menús siguen en 16:9.", "Widescreen fills the screen during the game and shows more of the field at the sides, without stretching. Menus stay in 16:9.")));
        a.addView(opcion(t("Público", "Crowd"), new String[] { "No", t("Cartón", "Cardboard"), t("Completo", "Full") }, publico, i -> publico = i,
            t("Cartón casi no gasta. Completo es como en la Vita, con más calor y batería.", "Cardboard costs almost nothing. Full is like the Vita, with more heat and battery use.")));
        b.addView(interruptor(t("Suavizado de bordes", "Edge smoothing"), suavizado, v -> suavizado = v, t("Quita los dientes de sierra. Apagarlo ayuda a tener más FPS.", "Smooths jagged edges. Turning it off helps get more FPS.")));
        b.addView(interruptor(t("Sombras de jugadores", "Player shadows"), sombras, v -> sombras = v, t("Dibuja la sombra de cada jugador en el campo.", "Draws each player's shadow on the field.")));
        b.addView(interruptor(enJuego() ? t("Jugadores en alta (al reiniciar)", "High quality players (restart)") : t("Jugadores en alta calidad", "High quality players"), jugAlta, v -> jugAlta = v, enJuego() ? t("Jugadores con más detalle. Se notará la próxima vez que abras el juego.", "More detailed players. You will see it the next time you open the game.")
            : t("Jugadores con más detalle. Gasta algo más.", "More detailed players. Uses a bit more power.")));
        b.addView(interruptor(t("Mostrar FPS", "Show FPS"), verFps, v -> verFps = v, t("Enseña los fotogramas por segundo mientras juegas.", "Shows frames per second while you play.")));
        b.addView(interruptor(t("Mostrar temperatura", "Show temperature"), verTemp, v -> verTemp = v, t("Enseña la temperatura del teléfono mientras juegas.", "Shows the phone temperature while you play.")));
        View raya = new View(this); raya.setBackgroundColor(LINEA); fuera.addView(raya, lp(LLENO, Math.max(1, dp(1)), 0));
        nota = texto(enJuego() ? t("El juego está en pausa. Los cambios se ven detrás al momento.", "The game is paused. Changes show behind right away.")
            : t("Toca una opción para ver qué hace. También se pueden cambiar jugando, con el engranaje de arriba.", "Tap an option to see what it does. You can also change them while playing, with the gear at the top."), 13, GRIS, 400);
        nota.setGravity(Gravity.CENTER_VERTICAL); nota.setMaxLines(2);
        fuera.addView(nota, lp(LLENO, dp(52), 0));
    }

    private void controles(LinearLayout c) {
        LinearLayout cols = caja(LinearLayout.HORIZONTAL), a = caja(LinearLayout.VERTICAL), b = caja(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams la = lp(0, JUSTO, 41); la.rightMargin = dp(36);
        cols.addView(a, la); cols.addView(b, lp(0, JUSTO, 59));
        c.addView(cols);
        /* muestra: el mando de verdad (MandoEnPantalla) en pequeño, con la forma de esta pantalla */
        android.graphics.Point pt = new android.graphics.Point(); getWindowManager().getDefaultDisplay().getRealSize(pt);
        final float forma = Math.max(pt.x, pt.y) / (float) Math.min(pt.x, pt.y);
        FrameLayout marco = new FrameLayout(this) {
            @Override protected void onMeasure(int w, int h) { int an = MeasureSpec.getSize(w); super.onMeasure(w, MeasureSpec.makeMeasureSpec(Math.round(an / forma), MeasureSpec.EXACTLY)); }
        };
        marco.setBackground(fondo(0xFF2B6B3C, 14)); marco.setClipToOutline(true);
        final MandoEnPantalla m = new MandoEnPantalla(this); m.muestra(); m.posiciones(ini);
        marco.addView(m, new FrameLayout.LayoutParams(LLENO, LLENO));
        final Runnable ver = () -> m.config(botones, tamBotones / 100f, opacidad / 100f);
        ver.run();
        a.addView(interruptor(t("Botones en pantalla", "On-screen buttons"), botones, v -> { botones = v; ver.run(); }, null));
        a.addView(deslizador(t("Tamaño", "Size"), 70, 140, tamBotones, v -> { tamBotones = v; ver.run(); }));
        a.addView(deslizador(t("Opacidad", "Opacity"), 20, 100, opacidad, v -> { opacidad = v; ver.run(); }));
        LinearLayout.LayoutParams le = lp(LLENO, dp(42), 0); le.topMargin = dp(10);
        a.addView(boton(t("Mover y cambiar tamaño", "Move and resize"), ACENTO, 0xFF1F5FD0, v -> ir(EDITOR)), le);
        TextView n = texto(t("También sirve un mando Bluetooth. En el partido, los botones redondos de arriba son: ocultar los controles y abrir este menú.",
                             "A Bluetooth controller also works. During the game, the round buttons at the top hide the controls and open this menu."), 13, GRIS, 400);
        n.setPadding(0, dp(14), 0, 0); a.addView(n);
        LinearLayout.LayoutParams lm = lp(LLENO, JUSTO, 0); lm.topMargin = dp(6); b.addView(marco, lm);
        TextView pie = texto(t("Así se verán en el partido", "This is how they will look in the game"), 13, GRIS, 400);
        pie.setGravity(Gravity.CENTER); pie.setPadding(0, dp(10), 0, 0); b.addView(pie, lp(LLENO, JUSTO, 0));
    }

    /* ---- colocar los botones: se arrastran con el dedo; el panel cambia el tamaño del elegido y se aparta solo ---- */
    private MandoEnPantalla edMando; private String edAntes;
    private void editor(FrameLayout raiz) {
        raiz.setBackgroundColor(enJuego() ? 0x4005122F : 0xFF24583A);
        final MandoEnPantalla m = edMando = new MandoEnPantalla(this);
        m.config(true, tamBotones / 100f, Math.max(60, opacidad) / 100f); m.posiciones(ini); edAntes = m.retrato();
        raiz.addView(m, new FrameLayout.LayoutParams(LLENO, LLENO));
        final LinearLayout p = caja(LinearLayout.VERTICAL); p.setPadding(dp(14), dp(10), dp(14), dp(12)); p.setBackground(fondo(0xF00D2150, 14)); p.setClickable(true);
        final TextView n = texto("", 14, TEXTO, 600); n.setGravity(Gravity.CENTER); n.setMaxLines(1);
        p.addView(n, lp(LLENO, dp(24), 0));
        LinearLayout f = caja(LinearLayout.HORIZONTAL); f.setGravity(Gravity.CENTER);
        final TextView tam = texto("", 15, TEXTO, 600); tam.setGravity(Gravity.CENTER);
        final MandoEnPantalla.Pieza[] sel = new MandoEnPantalla.Pieza[1];
        final Button menos = boton("−", PANEL2, 0xFF26478F, null), mas = boton("+", PANEL2, 0xFF26478F, null);
        menos.setTextSize(20); mas.setTextSize(20); menos.setContentDescription(t("Más pequeño", "Smaller")); mas.setContentDescription(t("Más grande", "Bigger"));
        f.addView(menos, lp(dp(64), dp(42), 0)); f.addView(tam, lp(dp(84), JUSTO, 0)); f.addView(mas, lp(dp(64), dp(42), 0));
        LinearLayout.LayoutParams lf = lp(LLENO, JUSTO, 0); lf.topMargin = dp(4); p.addView(f, lf);
        LinearLayout g = caja(LinearLayout.HORIZONTAL); g.setGravity(Gravity.CENTER);
        Button bf = boton(t("Restablecer", "Reset"), PANEL2, 0xFF26478F, null), bc = boton(t("Cancelar", "Cancel"), PANEL2, 0xFF26478F, null), bg = boton(t("Guardar", "Save"), ACENTO, 0xFF1F5FD0, null);
        for (Button x : new Button[] { bf, bc, bg }) {
            x.setTextSize(14); x.setPadding(dp(4), 0, dp(4), 0); x.setMaxLines(1);
            LinearLayout.LayoutParams l = lp(0, dp(40), 1); if (x != bf) l.leftMargin = dp(8); g.addView(x, l);
        }
        LinearLayout.LayoutParams lg = lp(LLENO, JUSTO, 0); lg.topMargin = dp(10); p.addView(g, lg);
        final FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(dp(316), JUSTO, Gravity.CENTER);
        raiz.addView(p, lp);

        final Runnable pone = () -> {
            boolean hay = sel[0] != null;
            n.setText(hay ? nombreDe(sel[0].id) : t("Arrastra un botón para moverlo", "Drag a button to move it"));
            tam.setText(hay ? Math.round(sel[0].tam * 100) + " %" : "—");
            for (Button x : new Button[] { menos, mas }) { x.setEnabled(hay); x.setAlpha(hay ? 1f : 0.4f); }
        };
        final Runnable aparta = () -> {   /* al centro, abajo o arriba: donde menos botones tape */
            int W = raiz.getWidth(), H = raiz.getHeight(), w = p.getWidth(), h = p.getHeight(), mejor = 0, mn = 9999, ay = dp(8);
            if (W == 0 || h == 0) return;
            int[] arr = { (H - h) / 2, H - h - ay, ay };
            for (int i = 0; i < 3; i++) { int k = m.tapados((W - w) / 2f, arr[i], (W + w) / 2f, arr[i] + h); if (k < mn) { mn = k; mejor = i; } }
            p.animate().translationY(arr[mejor] - (H - h) / 2f).setDuration(140);
        };
        m.edita(new MandoEnPantalla.AlEditar() {
            public void elegida(MandoEnPantalla.Pieza q) { sel[0] = q; pone.run(); }
            public void moviendo(boolean si) { p.setAlpha(si ? 0.3f : 1f); if (!si) aparta.run(); }
        });
        menos.setOnClickListener(v -> { if (sel[0] != null) { m.tamano(sel[0], sel[0].tam - 0.1f); pone.run(); aparta.run(); } });
        mas.setOnClickListener(v -> { if (sel[0] != null) { m.tamano(sel[0], sel[0].tam + 0.1f); pone.run(); aparta.run(); } });
        bf.setOnClickListener(v -> { m.fabrica(); aparta.run(); });
        bc.setOnClickListener(v -> ir(CONTROLES));
        bg.setOnClickListener(v -> guardaEditor());
        pone.run();
        raiz.addOnLayoutChangeListener((v, a, b, c, d, e, h, i, j) -> { if (c - a != i - e || d - b != j - h) raiz.post(aparta); });
    }
    private void guardaEditor() {
        edMando.guardaPosiciones(ini);
        if (guardar()) Toast.makeText(this, t("Botones guardados", "Buttons saved"), Toast.LENGTH_SHORT).show();
        ir(CONTROLES);
    }
    private void salirEditor() {
        if (edMando == null || edMando.retrato().equals(edAntes)) { ir(CONTROLES); return; }
        new AlertDialog.Builder(this).setMessage(t("¿Guardar los cambios de los botones?", "Save the button changes?"))
            .setNegativeButton(t("No guardar", "Don't save"), (q, w) -> ir(CONTROLES))
            .setPositiveButton(t("Guardar", "Save"), (q, w) -> guardaEditor()).show();
    }
    private static String nombreDe(String id) {
        switch (id) {
            case "triangulo": return t("Triángulo", "Triangle");
            case "circulo": return t("Círculo", "Circle");
            case "cruz": return t("Cruz", "Cross");
            case "cuadrado": return t("Cuadrado", "Square");
            case "cruceta": return t("Cruceta", "D-pad");
            case "palanca_izq": return t("Palanca izquierda", "Left stick");
            case "palanca_der": return t("Palanca derecha", "Right stick");
            default: return id.toUpperCase(java.util.Locale.ROOT);
        }
    }

    /* Multijugador en la misma wifi (docs/MULTIJUGADOR.md): el juego trae un modo de conexión directa por IP
     * (olHost / olConnect=). Crear sala = anfitrión; Unirse = conectar al código del amigo. */
    private void multi(LinearLayout c) {
        final String ip = ipWifi();
        LinearLayout cols = caja(LinearLayout.HORIZONTAL);
        LinearLayout a = caja(LinearLayout.VERTICAL), b = caja(LinearLayout.VERTICAL);
        for (LinearLayout x : new LinearLayout[] { a, b }) { x.setPadding(dp(18), dp(16), dp(18), dp(18)); x.setBackground(fondo(PANEL, 14)); }
        LinearLayout.LayoutParams lb = lp(0, LLENO, 1); lb.leftMargin = dp(16);
        cols.addView(a, lp(0, LLENO, 1)); cols.addView(b, lb);
        c.addView(cols, lp(LLENO, JUSTO, 0));

        a.addView(texto(t("Crear sala", "Create room"), 17, TEXTO, 600));
        a.addView(texto(ip == null ? t("Conéctate a una wifi para tener tu código.", "Connect to Wi-Fi to get your code.") : t("Dale este código a tu amigo.", "Give this code to your friend."), 13, ip == null ? MAL : GRIS, 400));
        TextView cod = titulo(ip == null ? "—" : codigoDe(ip), 40, false); cod.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams lc = lp(LLENO, dp(50), 0); lc.topMargin = dp(12); lc.bottomMargin = dp(14);
        a.addView(cod, lc);
        a.addView(boton(t("Crear sala", "Create room"), ACENTO, 0xFF1F5FD0, v -> empezar("host")), lp(LLENO, dp(46), 0));

        b.addView(texto(t("Unirse a una sala", "Join a room"), 17, TEXTO, 600));
        b.addView(texto(t("Escribe el código de tu amigo.", "Type your friend's code."), 13, GRIS, 400));
        final EditText e = new EditText(this);
        e.setHint(t("Código, por ejemplo 1.23", "Code, for example 1.23")); e.setTextColor(TEXTO); e.setHintTextColor(0xFF7F93BF); e.setTextSize(17);
        e.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL); e.setSingleLine(true);
        e.setKeyListener(android.text.method.DigitsKeyListener.getInstance("0123456789."));   /* deja escribir también una IP entera */
        GradientDrawable fe = fondo(FONDO, 10); fe.setStroke(dp(1), 0xFF38558F); e.setBackground(fe); e.setPadding(dp(14), 0, dp(14), 0);
        e.setText(ini.get("multijugador", "ultimo_codigo", ""));
        LinearLayout.LayoutParams le = lp(LLENO, dp(50), 0); le.topMargin = dp(12); le.bottomMargin = dp(14);
        b.addView(e, le);
        b.addView(boton(t("Unirse", "Join"), PANEL2, 0xFF26478F, v -> {
            String s = e.getText().toString().trim(), destino = ipDeCodigo(s, ipWifi());
            if (destino == null) { Toast.makeText(this, t("Código no válido (son números como 1.23)", "Invalid code (numbers like 1.23)"), Toast.LENGTH_LONG).show(); return; }
            ini.set("multijugador", "ultimo_codigo", s);
            empezar(destino);
        }), lp(LLENO, dp(46), 0));

        String ex = t("Experimental.", "Experimental.");
        SpannableString s = new SpannableString(ex + t(" Los dos teléfonos tienen que estar en la misma wifi y con la misma versión de la app. El partido puede cortarse o desincronizarse. Se juega en Exhibición y quien crea la sala juega en casa.",
            " Both phones must be on the same Wi-Fi and have the same app version. The game may drop or go out of sync. Play in Exhibition; the room creator plays at home."));
        s.setSpan(new ForegroundColorSpan(AVISO), 0, ex.length(), 0);
        TextView av = texto("", 13, GRIS, 400); av.setText(s); av.setPadding(0, dp(12), 0, 0);
        c.addView(av);
    }

    private void ajustes(LinearLayout c) {
        c.addView(filaAjuste(t("Idioma / Language", "Language / Idioma"), null, 0, segmento(new String[] { "Español", "English" }, en ? 1 : 0, i -> {
            ini.set("android", "idioma", i == 1 ? "en" : "es");
            guardar(); en = i == 1; comprobar(); pintar();
        }, null), dp(250)));
        View d = faltaEboot && permiso() ? botonEboot() : icono(todoBien ? R.drawable.ic_bien : R.drawable.ic_mal, todoBien ? OK : MAL);
        c.addView(filaAjuste(t("Archivos del juego", "Game files"), textoEstado, todoBien ? OK : MAL, d, faltaEboot && permiso() ? JUSTO : dp(24)));
        c.addView(filaAjuste(t("Valores por defecto", "Defaults"), t("Deja todas las opciones como venían", "Puts every option back to how it came"), GRIS,
            boton(t("Restaurar", "Restore"), PANEL2, 0xFF26478F, v -> new AlertDialog.Builder(this)
                .setMessage(t("¿Volver a los valores por defecto?", "Go back to the default options?"))
                .setNegativeButton(t("Cancelar", "Cancel"), null)
                .setPositiveButton(t("Restaurar", "Restore"), (q, w) -> {
                    res = 1; fps = 30; verFps = false; verTemp = true; pano = 0; suavizado = true; sombras = true; jugAlta = true; publico = 0;
                    botones = true; tamBotones = 100; opacidad = 80; MandoEnPantalla.borraPosiciones(ini, this);
                    if (guardar()) Toast.makeText(this, t("Opciones restauradas", "Options restored"), Toast.LENGTH_SHORT).show();
                    pintar();
                }).show()), dp(150)));
        c.addView(filaAjuste(t("¿Algo no funciona?", "Something not working?"), t("Manda un informe con tu teléfono, la versión y el último error. Lo ves antes de enviarlo.", "Send a report with your phone, version and last error. You see it before sending."), GRIS,
            boton(t("Enviar informe", "Send report"), PANEL2, 0xFF26478F, v -> { guardarSiHace(); Informe.ensenar(this, en, textoEstado); }), dp(150)));
        c.addView(filaAjuste(t("Versión", "Version"), null, 0, texto(Actualizacion.instalada(this), 15, GRIS, 400), JUSTO));
        c.getChildAt(c.getChildCount() - 1).setBackground(null);
    }
    private View filaAjuste(String tit, String sub, int colSub, View der, int ancho) {
        LinearLayout f = caja(LinearLayout.HORIZONTAL); f.setGravity(Gravity.CENTER_VERTICAL); f.setMinimumHeight(dp(64)); f.setPadding(0, dp(8), 0, dp(8));
        GradientDrawable g = new GradientDrawable(); g.setColor(LINEA);
        LayerDrawable l = new LayerDrawable(new Drawable[] { g }); l.setLayerHeight(0, Math.max(1, dp(1))); l.setLayerGravity(0, Gravity.BOTTOM); f.setBackground(l);
        LinearLayout x = caja(LinearLayout.VERTICAL); x.addView(texto(tit, 15, TEXTO, 400));
        if (sub != null) { TextView s = texto(sub, 13, colSub, 400); s.setPadding(0, dp(2), dp(16), 0); x.addView(s); }
        f.addView(x, lp(0, JUSTO, 1));
        f.addView(der, lp(ancho, der instanceof Button ? dp(42) : der instanceof ImageView ? dp(24) : JUSTO, 0));
        return f;
    }
    /* elegir el eboot.bin descifrado (p. ej. el de Vita3K) con el selector de archivos de Android */
    private Button botonEboot() {
        return boton(t("Elegir eboot.bin", "Choose eboot.bin"), ACENTO, 0xFF1F5FD0, v -> {
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            i.addCategory(Intent.CATEGORY_OPENABLE);
            i.setType("*/*");
            try { startActivityForResult(i, ELEGIR_EBOOT); }
            catch (Exception e) { Toast.makeText(this, e.toString(), Toast.LENGTH_LONG).show(); }
        });
    }

    interface AlElegir { void elegido(int i); }
    interface AlCambiar { void valor(int v); }
    interface AlMarcar { void marcado(boolean v); }
    private void explica(String s) { if (nota != null && s != null) nota.setText(s); }

    private View opcion(String tit, String[] ops, int sel, AlElegir f, String ayuda) {
        LinearLayout v = caja(LinearLayout.HORIZONTAL); v.setGravity(Gravity.CENTER_VERTICAL);
        v.addView(texto(tit, 15, TEXTO, 400), lp(dp(100), JUSTO, 0));
        v.addView(segmento(ops, sel, f, ayuda), lp(0, JUSTO, 1));
        LinearLayout.LayoutParams l = lp(LLENO, dp(48), 0); v.setLayoutParams(l);
        return v;
    }
    private View segmento(String[] ops, int sel, AlElegir f, String ayuda) {
        LinearLayout fila = caja(LinearLayout.HORIZONTAL); fila.setBackground(fondo(PANEL, 10)); fila.setPadding(dp(3), dp(3), dp(3), dp(3));
        final Button[] bs = new Button[ops.length];
        for (int i = 0; i < ops.length; i++) {
            final int k = i;
            Button b = boton(ops[i], PANEL, PANEL2, null); b.setTextSize(14); b.setPadding(dp(4), 0, dp(4), 0); b.setMaxLines(1);
            b.setOnClickListener(x -> { cambio(); for (int j = 0; j < bs.length; j++) pinta(bs[j], j == k); explica(ayuda); f.elegido(k); marcaPerfil(); });
            bs[i] = b; pinta(b, i == sel);
            fila.addView(b, lp(0, dp(38), 1));
        }
        return fila;
    }
    private void pinta(Button b, boolean on) {
        b.setBackground(tocable(on ? ACENTO : PANEL, on ? ACENTO : PANEL2, 8));
        b.setTextColor(on ? Color.WHITE : GRIS); b.setTypeface(letra(false, on ? 600 : 400, false)); b.setSelected(on);
    }
    private View deslizador(String tit, int min, int max, int val, AlCambiar f) {
        LinearLayout v = caja(LinearLayout.VERTICAL); v.setPadding(0, dp(10), 0, 0);
        LinearLayout h = caja(LinearLayout.HORIZONTAL);
        h.addView(texto(tit, 15, TEXTO, 400), lp(0, JUSTO, 1));
        final TextView n = texto(val + " %", 15, TEXTO, 400); h.addView(n);
        v.addView(h);
        SeekBar s = new SeekBar(this);
        s.setMax(max - min); s.setProgress(val - min); s.setContentDescription(tit);
        s.setProgressTintList(ColorStateList.valueOf(ACENTO)); s.setProgressBackgroundTintList(ColorStateList.valueOf(0xFF6F8AC4));
        GradientDrawable g = new GradientDrawable(); g.setShape(GradientDrawable.OVAL); g.setColor(Color.WHITE); g.setSize(dp(22), dp(22));
        s.setThumb(g); s.setSplitTrack(false); s.setPadding(dp(11), 0, dp(11), 0);
        s.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar sb, int p, boolean u) { cambio(); f.valor(p + min); n.setText((p + min) + " %"); }
            public void onStartTrackingTouch(SeekBar sb) {}
            public void onStopTrackingTouch(SeekBar sb) {}
        });
        v.addView(s, lp(LLENO, dp(34), 0));
        return v;
    }
    private View interruptor(String tit, boolean val, AlMarcar f, String ayuda) {
        Switch s = new Switch(this);
        s.setText(tit); s.setTextColor(TEXTO); s.setTextSize(15); s.setTypeface(letra(false, 400, false)); s.setChecked(val); s.setShowText(false);
        StateListDrawable pista = new StateListDrawable();
        pista.addState(new int[] { android.R.attr.state_checked }, fondo(ACENTO, 13)); pista.addState(new int[0], fondo(0xFF2A3F70, 13));
        GradientDrawable bola = new GradientDrawable(); bola.setShape(GradientDrawable.OVAL); bola.setColor(Color.WHITE); bola.setSize(dp(26), dp(26)); bola.setStroke(dp(6), Color.TRANSPARENT);   /* borde transparente: aire de 3 dp */
        s.setTrackDrawable(pista); s.setThumbDrawable(bola); s.setSwitchMinWidth(dp(46));
        s.setTrackTintList(null); s.setThumbTintList(null);
        s.setOnCheckedChangeListener((x, c) -> { cambio(); explica(ayuda); f.marcado(c); marcaPerfil(); });
        s.setLayoutParams(lp(LLENO, dp(39), 0));
        return s;
    }

    private static int clamp(int v, int a, int b) { return v < a ? a : v > b ? b : v; }

    /* Comprueba lo que necesita el juego en la carpeta ProjectBaseball (igual que launcher_android.c). */
    /* Un error al comprobar (p. ej. una carpeta rara en otro móvil) no debe cerrar la app: se enseña y ya. */
    private boolean comprobar() {
        porPreparar = faltaEboot = ebootMalo = false;
        try { return todoBien = comprobar0(); }
        catch (Throwable e) {
            android.util.Log.e("ProjectBaseball", "comprobar", e);
            textoEstado = t("✗ Error al comprobar los archivos: ", "✗ Error checking the files: ") + e;
            return todoBien = false;
        }
    }
    private boolean comprobar0() {
        if (!permiso()) {
            textoEstado = t("Toca JUGAR para darle a la app «Acceso a todos los archivos». Lo necesita para leer la carpeta ProjectBaseball.", "Tap PLAY to give the app \"All files access\". It needs it to read the ProjectBaseball folder.");
            return false;
        }
        StringBuilder sb = new StringBuilder();
        boolean todo = true;
        File arc = new File(Ini.CARPETA + "/PCSA00511/VITA_COMPRESSED_WAD.arc");
        String carpeta = ini.get("juego", "carpeta", "");
        if (!arc.exists() && !carpeta.isEmpty()) arc = new File(carpeta + "/VITA_COMPRESSED_WAD.arc");
        boolean arcOk = arc.exists(), claro = false;
        if (arcOk) {
            try (FileInputStream f = new FileInputStream(arc)) {
                byte[] m = new byte[4];
                claro = f.read(m) == 4 && m[0] == 'P' && m[1] == 'S' && m[2] == 'A' && m[3] == 'R';
            } catch (Exception e) { claro = false; }
        }
        boolean deVita3K = false;
        if (!(arcOk && claro)) {   /* ¿MLB 15 instalado en Vita3K? se usa su carpeta tal cual (sin copiar) */
            Vita3K.buscar();
            if (Vita3K.juego != null) {
                ini.set("juego", "carpeta", Vita3K.juego.getPath());
                ini.guardar();
                arcOk = claro = deVita3K = true;
            }
        }
        if (deVita3K) sb.append(t("✓ Carpeta del juego (de Vita3K)", "✓ Game folder (from Vita3K)"));
        else sb.append(arcOk ? (claro ? t("✓ Carpeta del juego (PCSA00511)", "✓ Game folder (PCSA00511)") : t("✗ PCSA00511 está CIFRADA (usa la de Vita3K)", "✗ PCSA00511 is ENCRYPTED (use the Vita3K one)")) : t("✗ Falta la carpeta PCSA00511", "✗ PCSA00511 folder missing"));
        todo &= arcOk && claro;
        File elf = new File(Ini.CARPETA + "/eboot.elf");
        String nota = null;
        boolean hayElf = elf.length() > 1000000, elfOk = hayElf && Eboot.compatible(elf);
        if (!elfOk) {   /* sin eboot.elf, o de otra versión: convertir un eboot.bin descifrado si está a mano */
            java.util.List<File> bins = Eboot.buscar();
            Vita3K.buscar();
            if (Vita3K.eboot != null) bins.add(Vita3K.eboot);
            for (File bin : bins) {
                final String origen = bin == Vita3K.eboot ? "Vita3K" : bin.getName();
                try (FileInputStream in = new FileInputStream(bin)) {
                    String e = Eboot.aElf(Eboot.leer(in), elf, en);
                    elfOk = e == null;
                    ebootMalo = Eboot.noCompatible(en).equals(e);
                    nota = elfOk ? t("     ✓ eboot (convertido de " + origen + ")", "     ✓ eboot (converted from " + origen + ")") : "     ✗ " + e;
                } catch (Exception ex) { nota = "     ✗ " + ex; }
                if (elfOk) break;
            }
            if (elfOk) { /* convertido */ }
            else if (hayElf) { ebootMalo = true; nota = "     ✗ " + Eboot.noCompatible(en); }
            else if (!bins.isEmpty()) { /* la nota ya dice por qué no vale */ }
            else if (Vita3K.ebootCif != null)
                nota = t("     ✗ falta el eboot: en Vita3K mantén pulsado MLB 15 → «Decrypt All SELF» y vuelve aquí",
                         "     ✗ eboot missing: in Vita3K long-press MLB 15 → \"Decrypt All SELF\" and come back");
            else if (Eboot.cifrado() != null)
                nota = t("     ✗ el eboot.bin está CIFRADO: toca «Elegir eboot.bin» y elige el descifrado de Vita3K",
                         "     ✗ eboot.bin is ENCRYPTED: tap \"Choose eboot.bin\" and pick the decrypted one from Vita3K");
        }
        sb.append(nota != null && elfOk ? nota : elfOk ? t("     ✓ eboot.elf", "     ✓ eboot.elf")
                  : nota != null ? nota : t("     ✗ falta el eboot: toca «Elegir eboot.bin»", "     ✗ eboot missing: tap \"Choose eboot.bin\""));
        todo &= elfOk;
        faltaEboot = !elfOk;
        /* libjuego.so (el juego traducido): si falta o es de otro eboot / otra versión, la app la prepara al tocar JUGAR */
        if (!elfOk) { /* sin eboot no hay nada que preparar todavía */ }
        else if (porPreparar = PreparacionActivity.faltaPreparar(this))
            sb.append(t("     ○ el juego se preparará al tocar JUGAR (solo la primera vez)", "     ○ the game will be prepared when you tap PLAY (first time only)"));
        else sb.append(t("     ✓ juego preparado", "     ✓ game prepared"));
        if (!todo && !(arcOk && claro) && Vita3K.instalado(this))
            sb.append(t("\nVita3K está instalado pero no veo MLB 15: si su carpeta está en Android/data, Android no deja leerla. "
                        + "En Vita3K cambia la carpeta del emulador a la memoria interna (p. ej. «Vita3K») o copia PCSA00511 a ProjectBaseball.",
                        "\nVita3K is installed but MLB 15 was not found: if its folder is in Android/data, Android blocks reading it. "
                        + "In Vita3K move the emulator folder to internal storage (e.g. \"Vita3K\") or copy PCSA00511 to ProjectBaseball."));
        if (!todo) sb.append(t("\nTodo va en la memoria interna, carpeta ProjectBaseball (junto a Download, DCIM...).", "\nEverything goes in internal storage, ProjectBaseball folder (next to Download, DCIM...)."));
        textoEstado = sb.toString().replaceAll(" {3,}", todo ? "   " : "\n");
        return todo;
    }

    private boolean guardar() {
        ini.setInt("video", "resolucion", res == 2 ? 2 : 1);
        ini.setInt("video", "media", res == 1 ? 1 : 0);
        ini.setInt("video", "fps_max", fps);
        ini.setInt("android", "fps", fps);   /* 30, o 60 = máximos (libres hasta 60). 40 fijos quitado el 2026-12-06 */
        ini.setInt("video", "mostrar_fps", verFps ? 1 : 0);
        ini.setInt("video", "mostrar_temp", verTemp ? 1 : 0);
        ini.setInt("android", "arranque_rapido", 1);   // siempre directo al menú (sin opción en pantalla)
        /* brillo, nitidez y ampliar imagen se quitaron del menú el 2026-12-23: siempre los valores de fábrica */
        ini.setInt("video", "brillo", 85);
        ini.setInt("video", "nitidez", 35);
        ini.setInt("video", "zoom", 100);
        ini.setInt("video", "panoramico", pano);
        ini.setInt("video", "suavizado", suavizado ? 1 : 0);
        ini.setInt("video", "sombra_jugadores", sombras ? 1 : 0);
        ini.setInt("video", "jugadores_alta", jugAlta ? 1 : 0);
        ini.setInt("android", "publico", publico == 1 ? 2 : publico == 2 ? 1 : 0);
        ini.setInt("pantalla_tactil", "botones", botones ? 1 : 0);
        ini.setInt("pantalla_tactil", "tamano", tamBotones);
        ini.setInt("pantalla_tactil", "opacidad", opacidad);
        boolean ok = ini.guardar();
        cambios = false;
        if (ok && enJuego()) ProjectBaseballActivity.aplicar(ini);
        if (!ok) Toast.makeText(this, t("No pude guardar ProjectBaseball.ini (¿falta el permiso?)", "Couldn't save ProjectBaseball.ini (missing permission?)"), Toast.LENGTH_LONG).show();
        return ok;
    }

    /* IPv4 de la wifi (o de cualquier interfaz de red local). */
    static String ipWifi() {
        try {
            String otra = null;
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!n.isUp() || n.isLoopback()) continue;
                for (InetAddress a : Collections.list(n.getInetAddresses())) {
                    if (!(a instanceof Inet4Address) || !a.isSiteLocalAddress()) continue;
                    if (n.getName().startsWith("wlan")) return a.getHostAddress();
                    if (otra == null) otra = a.getHostAddress();
                }
            }
            return otra;
        } catch (Exception e) { return null; }
    }
    /* Código de sala = las dos últimas cifras de la IP (192.168.1.23 -> 1.23). */
    static String codigoDe(String ip) {
        String[] p = ip.split("\\.");
        return p.length == 4 ? p[2] + "." + p[3] : ip;
    }
    /* Código -> IP: «23» (misma subred), «1.23» (mismas dos primeras cifras) o la IP entera. */
    static String ipDeCodigo(String c, String mia) {
        String[] p = c.split("\\.");
        for (String x : p) { try { int v = Integer.parseInt(x); if (v < 0 || v > 255) return null; } catch (Exception e) { return null; } }
        if (p.length == 4) return c;
        if (mia == null) return null;
        String[] m = mia.split("\\.");
        if (m.length != 4) return null;
        if (p.length == 2) return m[0] + "." + m[1] + "." + p[0] + "." + p[1];
        if (p.length == 1) return m[0] + "." + m[1] + "." + m[2] + "." + p[0];
        return null;
    }

    private void empezar() { empezar(null); }
    /* multi: null = partida normal, "host" = crear sala, una IP = unirse a esa sala */
    private void empezar(String multi) {
        if (!permiso()) { pedirPermiso(); return; }
        guardar();
        if (!comprobar()) {
            Toast.makeText(this, ebootMalo ? t("El eboot no es de la versión 1.01", "The eboot is not version 1.01") : t("Faltan archivos del juego", "Game files missing"), Toast.LENGTH_LONG).show();
            pagina = INICIO; pintar();   /* la portada dice qué falta */
            return;
        }
        if (PreparacionActivity.faltaPreparar(this)) {   /* primero generar libjuego.so dentro del teléfono */
            startActivity(new Intent(this, PreparacionActivity.class));
            finish();
            return;
        }
        Intent i = new Intent(this, ProjectBaseballActivity.class);
        if (multi != null) i.putExtra("multi", multi);
        startActivity(i);
        finish();
    }
}
