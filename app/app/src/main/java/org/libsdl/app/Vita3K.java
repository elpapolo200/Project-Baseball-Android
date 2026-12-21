package org.libsdl.app;

import android.content.Context;

import java.io.File;
import java.io.FileInputStream;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;

/* Detección automática de MLB 15 instalado en Vita3K (2026-12-05).
 * Vita3K deja el juego en <carpeta de Vita3K>/ux0/app/PCSA00511 con los .arc YA DESCIFRADOS (sirven tal cual: se
 * apunta [juego] carpeta ahí, sin copiar 4 GB). Su eboot.bin sigue cifrado (NPDRM): el descifrado lo deja Vita3K
 * con «Decrypt All SELF» en <carpeta de Vita3K>/cache/decrypted_selfs/PCSA00511/eboot.bin.
 * Por defecto Vita3K para Android usa Android/data/org.vita3k.emulator/files/vita, que Android 11+ no deja leer a
 * otras apps (ni con «Acceso a todos los archivos»): se intenta igual y, si no se puede, se avisa de cómo moverla. */
final class Vita3K {
    static final String PAQUETE = "org.vita3k.emulator", JUEGO = "PCSA00511";

    static File juego;       /* carpeta PCSA00511 en claro, o null */
    static File eboot;       /* eboot.bin descifrado (o ELF), o null */
    static File ebootCif;    /* eboot.bin cifrado de Vita3K (falta «Decrypt All SELF»), o null */
    static boolean buscado;

    static boolean instalado(Context c) {
        try { c.getPackageManager().getPackageInfo(PAQUETE, 0); return true; } catch (Exception e) { return false; }
    }

    private static boolean arcClaro(File d) {
        File a = new File(d, "VITA_COMPRESSED_WAD.arc");
        if (!a.isFile()) return false;
        try (FileInputStream f = new FileInputStream(a)) {
            byte[] m = new byte[4];
            return f.read(m) == 4 && m[0] == 'P' && m[1] == 'S' && m[2] == 'A' && m[3] == 'R';
        } catch (Exception e) { return false; }
    }

    /* raíces de almacenamiento: memoria interna y tarjetas SD */
    private static List<File> volumenes() {
        List<File> v = new ArrayList<>();
        v.add(android.os.Environment.getExternalStorageDirectory());
        File[] s = new File("/storage").listFiles();
        if (s != null) for (File f : s)
            if (f.isDirectory() && !f.getName().equals("emulated") && !f.getName().equals("self") && f.canRead()) v.add(f);
        return v;
    }

    /* carpetas de Vita3K: las conocidas y, además, cualquier carpeta con ux0/app/PCSA00511 o cache/decrypted_selfs a
     * poca profundidad (el usuario puede haber elegido otra en Vita3K) */
    private static final String[] SALTAR = { "Android", "DCIM", "Pictures", "Movies", "Music", "Ringtones", "Alarms",
        "Notifications", "Podcasts", "Audiobooks", "Recordings", "WhatsApp", "Telegram", "ProjectBaseball", "LOST.DIR" };

    private static List<File> raices() {
        List<File> r = new ArrayList<>();
        for (File vol : volumenes()) {
            String[] fijas = { "Android/data/" + PAQUETE + "/files/vita", "Android/data/" + PAQUETE + "/files", "Vita3K",
                               "vita3k", "Vita3K/Vita3K", "Vita3k", "vita", "Emulators/Vita3K", "emulators/vita3k" };
            for (String f : fijas) { File d = new File(vol, f); if (new File(d, "ux0").isDirectory() || new File(d, "cache").isDirectory()) r.add(d); }
            ArrayDeque<File> cola = new ArrayDeque<>();     /* búsqueda a lo ancho, hasta 4 niveles y 4000 carpetas */
            ArrayDeque<Integer> prof = new ArrayDeque<>();
            cola.add(vol); prof.add(0);
            int vistos = 0;
            while (!cola.isEmpty() && vistos < 4000) {
                File d = cola.poll(); int p = prof.poll(); vistos++;
                File[] hijos = d.listFiles();
                if (hijos == null) continue;
                for (File h : hijos) {
                    if (!h.isDirectory() || h.getName().startsWith(".")) continue;
                    if (p == 0) { boolean salta = false; for (String s : SALTAR) if (h.getName().equalsIgnoreCase(s)) salta = true; if (salta) continue; }
                    if (new File(h, "ux0/app/" + JUEGO).isDirectory() || new File(h, "cache/decrypted_selfs").isDirectory()) { if (!r.contains(h)) r.add(h); continue; }
                    if (p < 3) { cola.add(h); prof.add(p + 1); }
                }
            }
        }
        return r;
    }

    static void buscar() {
        if (buscado) return;
        buscado = true;
        for (File raiz : raices()) {
            File j = new File(raiz, "ux0/app/" + JUEGO);
            if (juego == null && arcClaro(j)) juego = j;
            File[] cand = { new File(raiz, "cache/decrypted_selfs/" + JUEGO + "/eboot.bin"),
                            new File(raiz.getParentFile(), "cache/decrypted_selfs/" + JUEGO + "/eboot.bin"),
                            new File(j, "eboot.bin") };
            for (File f : cand) {
                int e = Eboot.estado(f);
                if (e == Eboot.SI && eboot == null) eboot = f;
                else if (e == Eboot.CIFRADO && ebootCif == null) ebootCif = f;
            }
        }
        android.util.Log.i("ProjectBaseball", "Vita3K: juego=" + juego + " eboot=" + eboot + " cifrado=" + ebootCif);
    }

    /* para volver a buscar (al volver a la app tras usar Vita3K) */
    static void olvidar() { buscado = false; juego = eboot = ebootCif = null; }
}
