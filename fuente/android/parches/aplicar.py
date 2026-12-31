# Parches de Android sobre la copia del port (fuente\port), que sale del PC con
# sincronizar_desde_pc.ps1. Se aplican después de cada sincronización; son idempotentes.
#   py -I aplicar.py <ruta de fuente\port>
#
# 1. v3k sin bucles con índice variable (2026-11-09). En Adreno, una tabla privada del shader a la
#    que se accede con un índice que solo se conoce al ejecutar no cabe en registros: el driver le da
#    memoria privada por cada hilo de la GPU y por cada pipeline. Con los bancos de registros de la
#    Vita (pa/sa/r/outs, ~1,7 KB por invocación) y ~200 pipelines del estadio, la memoria del driver
#    («GL mtrack») subía de 0,8 a 3,9 GB al cargar el partido y Android cerraba el juego. Los dos
#    bucles (copiar los uniformes al banco sa y poner a cero outs) se desenrollan con índices fijos.
import sys, os

raiz = sys.argv[1]
f = os.path.join(raiz, 'v3k', 'src', 'shader', 'spirv_recompiler.cpp')
s = open(f, encoding='utf-8').read()
cambios = 0

ini = s.index('static void copy_uniform_block_to_register(')
fin = s.index('\n}\n', ini) + 3
nuevo = r'''static void copy_uniform_block_to_register(spv::Builder &builder, spv::Id sa_bank, spv::Id block, spv::Id ite, const int start, const int vec4_count) {
    // ANDROID: desenrollado con índices fijos (ver fuente/android/parches/aplicar.py).
    (void)ite;
    int start_in_vec4_granularity = start / 4;

    for (int k = 0; k < vec4_count; k++) {
        spv::Id to_copy = utils::create_access_chain(builder, spv::StorageClassStorageBuffer, block, { builder.makeIntConstant(k) });
        to_copy = builder.createLoad(to_copy, spv::NoPrecision);
        spv::Id dest = utils::create_access_chain(builder, spv::StorageClassPrivate, sa_bank, { builder.makeIntConstant(k + start_in_vec4_granularity) });

        if (start % 4 == 0) {
            builder.createStore(to_copy, dest);
        } else {
            spv::Id dest_friend = utils::create_access_chain(builder, spv::StorageClassPrivate, sa_bank, { builder.makeIntConstant(k + start_in_vec4_granularity + 1) });

            std::vector<spv::Id> ops_copy_1 = { builder.createLoad(dest, spv::NoPrecision), to_copy };
            std::vector<spv::Id> ops_copy_2 = { builder.createLoad(dest_friend, spv::NoPrecision), to_copy };

            for (int i = 0; i < start % 4; i++) {
                ops_copy_1.push_back(i);
                ops_copy_2.push_back(4 + (4 - start % 4) + i);
            }

            for (int i = 0; i < (4 - start % 4); i++) {
                ops_copy_1.push_back(4 + i);
                ops_copy_2.push_back((start % 4) + i);
            }

            to_copy = builder.createOp(spv::OpVectorShuffle, builder.getTypeId(to_copy), ops_copy_1);
            spv::Id to_copy_2 = builder.createOp(spv::OpVectorShuffle, builder.getTypeId(to_copy), ops_copy_2);

            builder.createStore(to_copy, dest);
            builder.createStore(to_copy_2, dest_friend);
        }
    }
}
'''
if 'ANDROID: desenrollado' not in s[ini:fin]:
    s = s[:ini] + nuevo + s[fin:]
    cambios += 1

viejo = '''            utils::make_for_loop(b, ite, b.makeIntConstant(0), b.makeIntConstant(REG_O_COUNT / 4), [&]() {
                spv::Id dest = utils::create_access_chain(b, spv::StorageClassPrivate, parameters.outs, { b.createLoad(ite, spv::NoPrecision) });
                b.createStore(rezero_v, dest);
            });'''
nuevo2 = '''            (void)ite;   // ANDROID: desenrollado con índices fijos (ver fuente/android/parches/aplicar.py)
            for (int k = 0; k < REG_O_COUNT / 4; k++) {
                spv::Id dest = utils::create_access_chain(b, spv::StorageClassPrivate, parameters.outs, { b.makeIntConstant(k) });
                b.createStore(rezero_v, dest);
            }'''
if viejo in s:
    s = s.replace(viejo, nuevo2, 1)
    cambios += 1

open(f, 'w', encoding='utf-8').write(s)

# 2. Nombre de cada hilo de la Vita en el hilo de Linux (para medir la CPU por hilo en el teléfono).
f2 = os.path.join(raiz, 'host', 'hle_kernel.c')
s2 = open(f2, encoding='utf-8').read()
viejo2 = '    port_watch_thread_start();          /* MLB15_VIGILA (watchdog.c) */\n'
nuevo2b = viejo2 + '#ifdef __ANDROID__\n    { extern void pb_nombre_hilo(const char *); pb_nombre_hilo(t->name); }   /* ANDROID: parches/aplicar.py */\n#endif\n'
if viejo2 in s2 and 'pb_nombre_hilo' not in s2:
    s2 = s2.replace(viejo2, nuevo2b, 1); cambios += 1
    open(f2, 'w', encoding='utf-8').write(s2)

# 3. Limitador de FPS sin espera activa: en Windows Sleep es impreciso y el último 1,5 ms se espera
#    cediendo la CPU en bucle; en Android nanosleep es preciso y se duerme todo.
f3 = os.path.join(raiz, 'host', 'hle_display.c')
s3 = open(f3, encoding='utf-8').read()
viejo3 = """            if (falta > 0.002) Sleep((DWORD)((falta - 0.0015) * 1000.0));
            do { SwitchToThread(); QueryPerformanceCounter(&now); } while (now.QuadPart / f < plazo);"""
nuevo3 = """#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (sin espera activa) */
            { struct timespec ts = { (time_t)falta, (long)((falta - (double)(time_t)falta) * 1e9) }; nanosleep(&ts, NULL); }
#else
            if (falta > 0.002) Sleep((DWORD)((falta - 0.0015) * 1000.0));
            do { SwitchToThread(); QueryPerformanceCounter(&now); } while (now.QuadPart / f < plazo);
#endif"""
if viejo3 in s3 and 'sin espera activa' not in s3:
    s3 = s3.replace(viejo3, nuevo3, 1); cambios += 1
    open(f3, 'w', encoding='utf-8').write(s3)

# 4. Esperas con timeout 0 (sondeos) que duermen de verdad. El juego sondea semáforos y el LwMutex
#    «Render» con timeout 0 cientos de miles de veces por segundo. En PC se cede la CPU 4 veces y se
#    duerme 1 ms; en Android cada cesión/despertar es una llamada al núcleo y el perfil del partido
#    salía con el 60 % de la CPU en syscall/nanosleep/sched_yield (~1 núcleo entre 10 hilos parados).
#    Aquí el sondeo fallido espera 1-2 ms EN la variable de condición del objeto: si llega la señal se
#    despierta al momento (sin retraso) y toma el semáforo/mutex; si no, devuelve timeout como antes.
f4 = os.path.join(raiz, 'host', 'hle_kernel.c')
s4 = open(f4, encoding='utf-8').read()
viejo4 = """    while (o->count < need) {
        if (!SleepConditionVariableCS(&o->cv, &o->cs, ms)) {
            LeaveCriticalSection(&o->cs);
            if (ms == 0) poll_backoff();"""
nuevo4 = """    while (o->count < need) {
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (sondeo que duerme en la variable de condición) */
        if (ms == 0) {
            SleepConditionVariableCS(&o->cv, &o->cs, ++t_failed_polls < 3 ? 1 : 2);
            if (o->count >= need) break;
            LeaveCriticalSection(&o->cs);
            r0 = ERR_WAIT_TIMEOUT;
            return;
        }
#endif
        if (!SleepConditionVariableCS(&o->cv, &o->cs, ms)) {
            LeaveCriticalSection(&o->cs);
            if (ms == 0) poll_backoff();"""
if viejo4 in s4 and 'sondeo que duerme' not in s4:
    s4 = s4.replace(viejo4, nuevo4, 1); cambios += 1
viejo5 = """        vueltas++;
        if (try_only || !SleepConditionVariableCS(&o->cv, &o->cs, ms)) {"""
nuevo5 = """        vueltas++;
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (sondeo que duerme en la variable de condición) */
        if (!try_only && ms == 0) {
            SleepConditionVariableCS(&o->cv, &o->cs, 1);
            if (o->recursion <= 0) continue;
            LeaveCriticalSection(&o->cs);
            return ERR_WAIT_TIMEOUT;
        }
#endif
        if (try_only || !SleepConditionVariableCS(&o->cv, &o->cs, ms)) {"""
if viejo5 in s4 and s4.count('sondeo que duerme') < 2:
    s4 = s4.replace(viejo5, nuevo5, 1); cambios += 1
open(f4, 'w', encoding='utf-8').write(s4)

# 5. Audio sin sondeo: para no adelantarse más de 4 bloques, el hilo de audio preguntaba cada 1 ms
#    cuánto quedaba en la cola de SDL (1000 despertares por segundo). Se calcula lo que sobra y se
#    duerme eso de una vez.
f5 = os.path.join(raiz, 'host', 'hle_audio.c')
s5 = open(f5, encoding='utf-8').read()
viejo5 = "    while (SDL_GetQueuedAudioSize(g_dev) > block * 4) Sleep(1);\n"
nuevo5 = """#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (audio sin sondeo) */
    for (Uint32 q; (q = SDL_GetQueuedAudioSize(g_dev)) > block * 4;)
        Sleep((DWORD)((uint64_t)(q - block * 4) * 1000ull / ((uint64_t)freq * 4ull)) + 1);
#else
    while (SDL_GetQueuedAudioSize(g_dev) > block * 4) Sleep(1);
#endif
"""
if viejo5 in s5 and 'audio sin sondeo' not in s5:
    s5 = s5.replace(viejo5, nuevo5, 1); cambios += 1
    open(f5, 'w', encoding='utf-8').write(s5)

# 6. Sondeos de semáforo que siguen fallando mucho rato (hilos Kinematics parados): la espera en la
#    variable de condición sube a 4 ms (una señal sigue despertando al momento).
f6 = os.path.join(raiz, 'host', 'hle_kernel.c')
s6 = open(f6, encoding='utf-8').read()
viejo6 = "SleepConditionVariableCS(&o->cv, &o->cs, ++t_failed_polls < 3 ? 1 : 2);"
nuevo6 = "SleepConditionVariableCS(&o->cv, &o->cs, ++t_failed_polls < 3 ? 1 : t_failed_polls < 40 ? 2 : 4);"
if viejo6 in s6:
    s6 = s6.replace(viejo6, nuevo6, 1); cambios += 1
    open(f6, 'w', encoding='utf-8').write(s6)

# 7. Los búferes de pantalla (sceDisplaySetFrameBuf) no vuelven a la memoria del juego: la presentación
#    sale de la imagen de la GPU y la CPU no los lee. Eran 2 de las ~10 escenas por fotograma que se
#    copiaban GPU -> memoria intermedia -> memoria del juego (2,3 MB por fotograma). Si la CPU los
#    escribe, el hash de la memoria cambia y la escena siguiente los recarga como siempre.
#    PB_FB_MEMORIA=1 vuelve a copiarlos.
f7 = os.path.join(raiz, 'host', 'gpu_vk.c')
s7 = open(f7, encoding='utf-8').read()
if 'pb_fb_solo_gpu' not in s7:
    defs = """
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (búferes de pantalla solo en la GPU) */
int port_display_is_framebuf(uint32_t addr);
static int pb_fb_solo_gpu(uint32_t a) {
    static int on = -1;
    if (on < 0) { const char *e = getenv("PB_FB_MEMORIA"); on = !(e && *e == '1'); }
    return on && port_display_is_framebuf(a);
}
#define PB_FB_SOLO_GPU(t) pb_fb_solo_gpu((t)->addr)
#else
#define PB_FB_SOLO_GPU(t) 0
#endif
"""
    ancla = 'static void scene_finish(Target *t) {'
    v1 = '    uint8_t *dst = t->resident ? NULL : (uint8_t *)vita_mem_ptr(t->addr, t->gstride * t->h * bpp);'
    n1 = '    uint8_t *dst = (t->resident || PB_FB_SOLO_GPU(t)) ? NULL : (uint8_t *)vita_mem_ptr(t->addr, t->gstride * t->h * bpp);'
    v2 = '    if (!t->resident || (volcar && t->addr == volcar)) {'
    n2 = '    if ((!t->resident && !PB_FB_SOLO_GPU(t)) || (volcar && t->addr == volcar)) {'
    i = s7.index(ancla)
    # la definición va antes de la primera función que la usa (el fin de escena con la copia a la GPU está antes de scene_finish o después: ponerla al principio del archivo tras los includes)
    j = s7.index('\n', s7.index('#include "gpu.h"')) + 1 if '#include "gpu.h"' in s7 else 0
    if v1 in s7 and v2 in s7:
        s7 = s7[:j] + defs + s7[j:]
        s7 = s7.replace(v1, n1, 1).replace(v2, n2, 1)
        cambios += 1
        open(f7, 'w', encoding='utf-8').write(s7)

# 8. Más escenas en vuelo con búferes más pequeños. El juego hace ~55 escenas por fotograma y con 4 en
#    vuelo el hilo de dibujo pasaba ~20 % del tiempo esperando a la GPU (21 -> 23 FPS con 8). Para no
#    gastar más memoria, los búferes por escena bajan a lo medido en el partido con margen
#    (vértices 8,3 MB -> 16; índices 1,4 -> 3; uniformes 1,6 -> 3; subidas -> 4).
#    2026-11-09: 16 en vuelo. Con 8 la GPU iba a ~220 MHz (la escena principal se entrega de golpe y
#    entre medias la GPU se queda sin trabajo, así que Android no le sube el reloj) y el hilo de
#    dibujo esperaba ~160 ms/s a que acabara: 101 de 129 fotogramas pasaban de 36 ms.
f8 = os.path.join(raiz, 'host', 'gpu_vk.c')
s8 = open(f8, encoding='utf-8').read()
reps = [
    ('#define VB_SIZE   (32u << 20)', '#ifdef __ANDROID__\n#define VB_SIZE   (16u << 20)   /* ANDROID: parches/aplicar.py */\n#else\n#define VB_SIZE   (32u << 20)\n#endif'),
    ('#define IB_SIZE   (8u << 20)', '#ifdef __ANDROID__\n#define IB_SIZE   (3u << 20)\n#else\n#define IB_SIZE   (8u << 20)\n#endif'),
    ('#define MB_SIZE   (8u << 20)', '#ifdef __ANDROID__\n#define MB_SIZE   (3u << 20)\n#else\n#define MB_SIZE   (8u << 20)\n#endif'),
    ('#define NCTX 8\n', '#ifdef __ANDROID__\n#define NCTX 16   /* ANDROID: parches/aplicar.py */\n#else\n#define NCTX 8\n#endif\n'),
    ('#define UP_SIZE (8u << 20)', '#ifdef __ANDROID__\n#define UP_SIZE (4u << 20)\n#else\n#define UP_SIZE (8u << 20)\n#endif\n/* (en PC 8 MB) */'),
    ('            g_nctx = e ? atoi(e) : 4;', '#ifdef __ANDROID__\n            g_nctx = e ? atoi(e) : 10;   /* ANDROID: parches/aplicar.py (10: 29,7 FPS y 3,6 GB; 16: igual y 4,9 GB; 8: 28,3) */\n#else\n            g_nctx = e ? atoi(e) : 4;\n#endif'),
]
if '#ifdef __ANDROID__\n#define VB_SIZE' not in s8:   # (antes miraba «16u»: el parche 42 lo sube a 32 y se volvía a aplicar)
    for v, n in reps:
        if v in s8:
            s8 = s8.replace(v, n, 1); cambios += 1
    open(f8, 'w', encoding='utf-8').write(s8)

# (9. La intro con logos se deja como en el original: lo pidió el usuario el 2026-11-09.)

# 10. do_draw: índices en rango compacto sin tabla de sellos. Para cada dibujo se renumeraban los
#     vértices usados con g_stamp/g_slot (tablas grandes, accesos al azar: ~8 % del hilo de dibujo en el
#     teléfono). Si los índices caen en un rango [mín, máx] poco mayor que su número (lo normal en
#     mallas), se usa el rango tal cual: g_vsrc = mín + i, índice = x - mín.
f10 = os.path.join(raiz, 'host', 'gxm.c')
s10 = open(f10, encoding='utf-8').read()
v10 = """    uint32_t nvb = 0;
    if (++g_stamp_id == 0) { memset(g_stamp, 0, sizeof(g_stamp)); g_stamp_id = 1; }
    for (uint32_t i = 0; i < icount; i++) {"""
n10 = """    uint32_t nvb = 0;
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (índices en rango compacto) */
    {
        uint32_t lo = 0xFFFFFFFFu, hi = 0;
        if (u32) { for (uint32_t i = 0; i < icount; i++) { uint32_t x; memcpy(&x, ip + 4 * i, 4); if (x < lo) lo = x; if (x > hi) hi = x; } }
        else { const uint16_t *h16 = (const uint16_t *)ip; for (uint32_t i = 0; i < icount; i++) { uint32_t x = h16[i]; if (x < lo) lo = x; if (x > hi) hi = x; } }
        if (icount && hi < MAX_INDEX_VALUE && hi - lo < MAX_DRAW_VERTS && hi - lo + 1 <= icount + icount / 2 + 64) {
            nvb = hi - lo + 1;
            for (uint32_t i = 0; i < nvb; i++) g_vsrc[i] = lo + i;
            if (u32) { for (uint32_t i = 0; i < icount; i++) { uint32_t x; memcpy(&x, ip + 4 * i, 4); g_idx[i] = x - lo; } }
            else { const uint16_t *h16 = (const uint16_t *)ip; for (uint32_t i = 0; i < icount; i++) g_idx[i] = (uint32_t)h16[i] - lo; }
            goto indices_listos;
        }
    }
#endif
    if (++g_stamp_id == 0) { memset(g_stamp, 0, sizeof(g_stamp)); g_stamp_id = 1; }
    for (uint32_t i = 0; i < icount; i++) {"""
v10b = """    uint32_t maxsrc = 0;
    for (uint32_t i = 0; i < nvb; i++) if (g_vsrc[i] > maxsrc) maxsrc = g_vsrc[i];"""
n10b = """#ifdef __ANDROID__
indices_listos:;
#endif
    uint32_t maxsrc = 0;
    for (uint32_t i = 0; i < nvb; i++) if (g_vsrc[i] > maxsrc) maxsrc = g_vsrc[i];"""
if v10 in s10 and v10b in s10 and 'rango compacto' not in s10:
    s10 = s10.replace(v10, n10, 1).replace(v10b, n10b, 1); cambios += 1
    open(f10, 'w', encoding='utf-8').write(s10)

# 11. Superficies extra solo en la GPU (pruebas): PB_SOLO_GPU=dir,dir,... (hex). Amplía el parche 7.
f11 = os.path.join(raiz, 'host', 'gpu_vk.c')
s11 = open(f11, encoding='utf-8').read()
v11 = "    return on && port_display_is_framebuf(a);"
n11 = """    if (!on) return 0;
    if (port_display_is_framebuf(a)) return 1;
    static uint32_t extra[16]; static int nextra = -1;
    if (nextra < 0) {
        nextra = 0;
        const char *e = getenv("PB_SOLO_GPU");
        for (const char *q = e; q && *q && nextra < 16; ) { extra[nextra++] = (uint32_t)strtoul(q, NULL, 16); q = strchr(q, ','); if (q) q++; }
    }
    for (int i = 0; i < nextra; i++) if (extra[i] == a) return 1;
    return 0;"""
if v11 in s11 and 'PB_SOLO_GPU' not in s11:
    s11 = s11.replace(v11, n11, 1); cambios += 1
    open(f11, 'w', encoding='utf-8').write(s11)

# 12. Resumen de escenas (pruebas): PB_RESUMEN=N lista las escenas del fotograma N con su superficie,
#     dibujos e índices, agrupados por par de programas (fragmento + vértice) y los nombres de las
#     texturas del fragmento (para saber qué sistema del juego dibuja cada cosa).
f12 = os.path.join(raiz, 'host', 'gxm.c')
s12 = open(f12, encoding='utf-8').read()
if 'pb_res_empieza' not in s12:
    defs = r"""
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (resumen de escenas, PB_RESUMEN=fotograma) */
static int pb_res_on = -1, pb_res_activo; static long pb_res_fot; static unsigned pb_res_nesc;
typedef struct { uint32_t f, v; unsigned n, idx; } PbRes;
static PbRes pb_res[96]; static int pb_nres; static unsigned pb_res_draws, pb_res_idx;
static uint32_t pb_res_addr, pb_res_w, pb_res_h;
static void pb_res_nombre(uint32_t g, char *b, size_t n) {
    size_t k = 0; b[0] = 0;
    if (!g) { snprintf(b, n, "?"); return; }
    uint32_t np = gxp_nparams(g), base = gxp_params(g);
    for (uint32_t i = 0; i < np && i < 64 && k + 2 < n; i++) {
        if (p_cat(base + 16 * i) != 2) continue;
        char nm[48]; p_name_str(base + 16 * i, nm, sizeof(nm));
        k += (size_t)snprintf(b + k, n - k, "%s%s", k ? "+" : "", nm);
    }
    if (!b[0]) snprintf(b, n, "(sin texturas)");
}
static void pb_res_empieza(uint32_t addr, uint32_t w, uint32_t h) {
    if (pb_res_on < 0) { const char *e = getenv("PB_RESUMEN"); pb_res_on = e ? 1 : 0; pb_res_fot = e ? atol(e) : 0; }
    if (!pb_res_on || pb_res_activo == 2) return;
    extern unsigned port_display_frames(void);
    unsigned fr = port_display_frames();
    if (!pb_res_activo && (long)fr >= pb_res_fot) { pb_res_activo = 1; pb_res_fot = fr; printf("[resumen] === fotograma %u ===\n", fr); }
    else if (pb_res_activo == 1 && (long)fr > pb_res_fot) { pb_res_activo = 2; printf("[resumen] === fin: %u escenas ===\n", pb_res_nesc); return; }
    if (pb_res_activo != 1) return;
    pb_nres = 0; pb_res_draws = pb_res_idx = 0; pb_res_addr = addr; pb_res_w = w; pb_res_h = h; pb_res_nesc++;
}
static void pb_res_draw(uint32_t fg, uint32_t vg, uint32_t n) {
    if (pb_res_activo != 1) return;
    pb_res_draws++; pb_res_idx += n;
    for (int k = 0; k < pb_nres; k++) if (pb_res[k].f == fg && pb_res[k].v == vg) { pb_res[k].n++; pb_res[k].idx += n; return; }
    if (pb_nres < 96) { pb_res[pb_nres].f = fg; pb_res[pb_nres].v = vg; pb_res[pb_nres].n = 1; pb_res[pb_nres].idx = n; pb_nres++; }
}
static void pb_res_termina(void) {
    if (pb_res_activo != 1) return;
    printf("[resumen] escena %u 0x%08X %ux%u: %u dibujos, %u indices, %d programas\n", pb_res_nesc, pb_res_addr, pb_res_w, pb_res_h,
           pb_res_draws, pb_res_idx, pb_nres);
    for (int a = 0; a < pb_nres; a++) for (int b = a + 1; b < pb_nres; b++)
        if (pb_res[b].n > pb_res[a].n) { PbRes t = pb_res[a]; pb_res[a] = pb_res[b]; pb_res[b] = t; }
    for (int k = 0; k < pb_nres; k++) {
        char nf[200], nv[200]; pb_res_nombre(pb_res[k].f, nf, sizeof(nf));
        nv[0] = 0;
        { uint32_t g = pb_res[k].v; uint32_t np = g ? gxp_nparams(g) : 0, base = g ? gxp_params(g) : 0; size_t q = 0;
          for (uint32_t i = 0; i < np && i < 64 && q + 2 < sizeof(nv); i++) if (p_cat(base + 16 * i) == 1) {
              char nm[48]; p_name_str(base + 16 * i, nm, sizeof(nm)); q += (size_t)snprintf(nv + q, sizeof(nv) - q, "%s%s", q ? "," : "", nm);
              if (q > 60) break; } }
        printf("[resumen]    %4u dib %7u idx  f=0x%08X v=0x%08X  tex: %s | vu: %s\n", pb_res[k].n, pb_res[k].idx, pb_res[k].f, pb_res[k].v, nf, nv);
    }
}
#define PB_RES_EMPIEZA(a, w, h) pb_res_empieza(a, w, h)
#define PB_RES_DRAW(f, v, n) pb_res_draw(f, v, n)
#define PB_RES_TERMINA() pb_res_termina()
#else
#define PB_RES_EMPIEZA(a, w, h) ((void)0)
#define PB_RES_DRAW(f, v, n) ((void)0)
#define PB_RES_TERMINA() ((void)0)
#endif
"""
    ancla = 'void vita_hle_sceGxmBeginScene(void) {'
    vb = "    Surf *s = surf_find(arg(2));\n    c->in_scene = 1;\n"
    nb = "    Surf *s = surf_find(arg(2));\n    PB_RES_EMPIEZA(s ? s->data : 0, s ? s->w : 0, s ? s->h : 0);\n    c->in_scene = 1;\n"
    ve = "void vita_hle_sceGxmEndScene(void) {\n    Ctx *c = ctx_find(r0);\n    if (!c) { r0 = GXM_ERR_INVALID_VALUE; return; }\n"
    ne = ve + "    PB_RES_TERMINA();\n"
    vd = "    uint32_t ptype = prim >> 26;                   /* 0 tri, 1 lines, 2 points, 3 strip, 4 fan */\n"
    nd = "    PB_RES_DRAW(f->gxp, v->gxp, icount);\n" + vd
    if ancla in s12 and vb in s12 and ve in s12 and vd in s12:
        s12 = s12.replace(ancla, defs + ancla, 1).replace(vb, nb, 1).replace(ve, ne, 1).replace(vd, nd, 1)
        cambios += 1
        open(f12, 'w', encoding='utf-8').write(s12)
    else:
        print('AVISO: parche 12 no aplicado (no encontré los anclajes)')

# 13. Sin público (opción): [android] publico=0 o PB_PUBLICO=0. El público son figuras planas
#     (fragmento con el sampler CrowdSpriteTextureSampler, ~47 dibujos en la escena principal) que
#     leen un atlas que el juego dibuja cada fotograma con ~40 espectadores 3D con esqueleto (escena de
#     256x256 y otra de 512x1024 sobre la misma superficie, ~70 000 índices). Se saltan las figuras y,
#     apuntando la superficie del atlas que leían, también los dibujos de esas escenas.
f13 = os.path.join(raiz, 'host', 'gxm.c')
s13 = open(f13, encoding='utf-8').read()
if 'pb_sin_publico' not in s13:
    defs = r"""
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (sin público, [android] publico=0) */
static int pb_sin_publico(Ctx *c, FProg *f) {
    static int on = -1;
    static uint32_t atlas[8]; static int natlas;
    static struct { uint32_t gxp; int8_t es; } cache[512];
    if (on < 0) {
        extern int launcher_ini_int(const char *section, const char *key, int def);
        const char *e = getenv("PB_PUBLICO");
        on = e && *e ? (*e == '0') : !launcher_ini_int("android", "publico", 0);   /* por defecto sin público */
        if (on) printf("[publico] sin público (android publico=0)\n");
    }
    if (!on) return 0;
    uint32_t t = gpu_target_addr();
    for (int i = 0; i < natlas; i++) if (atlas[i] == t) return 1;   /* escena del atlas del público */
    uint32_t h = (f->gxp >> 4) & 511;
    if (cache[h].gxp != f->gxp) {
        cache[h].gxp = f->gxp;
        cache[h].es = gxp_find(f->gxp, "CrowdSpriteTextureSampler") ? 1 : 0;
    }
    if (!cache[h].es) return 0;
    uint32_t p = gxp_find(f->gxp, "CrowdSpriteTextureSampler");
    const uint8_t *tw = p ? frag_tex_words(c, (int)p_res(p)) : NULL;
    if (tw) {
        GpuTexture tx; memset(&tx, 0, sizeof(tx)); tex_from_words(tw, &tx);
        int k; for (k = 0; k < natlas && atlas[k] != tx.data; k++) {}
        if (k == natlas && natlas < 8 && tx.data) { atlas[natlas++] = tx.data; printf("[publico] atlas en 0x%08X: sus escenas no se dibujan\n", tx.data); }
    }
    return 1;
}
#endif
"""
    ancla = 'static void do_draw(Ctx *c, uint32_t vprog, const uint32_t streams[16], uint32_t prim, uint32_t itype,'
    vd = "    PB_RES_DRAW(f->gxp, v->gxp, icount);\n"
    nd = vd + "#ifdef __ANDROID__\n    if (pb_sin_publico(c, f)) { g_skipped++; return; }\n#endif\n"
    if ancla in s13 and vd in s13:
        s13 = s13.replace(ancla, defs + ancla, 1).replace(vd, nd, 1)
        cambios += 1
        open(f13, 'w', encoding='utf-8').write(s13)
    else:
        print('AVISO: parche 13 no aplicado')

# 14. Vértices sin copia intermedia. prepara_crudo copiaba los vértices del juego a g_cbuf y luego
#     gpu_draw_v3k_crudo los copiaba otra vez al búfer de la GPU (en el acto). Si están seguidos en la
#     memoria del juego (rango, por instancia o sin paso: casi todos), se pasa el puntero directo y se
#     copian una sola vez.
f14 = os.path.join(raiz, 'host', 'gxm.c')
s14 = open(f14, encoding='utf-8').read()
v14 = """        uint8_t *dst = g_cbuf[b];
        if (!stride) memcpy(dst, base, need[b]);"""
n14 = """        uint8_t *dst = g_cbuf[b];
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (vértices sin copia intermedia) */
        if (!stride) { bdata[b] = base; bbytes[b] = need[b]; continue; }
        if (lay->inst[b]) { bdata[b] = base; bbytes[b] = (ninst - 1) * stride + need[b]; continue; }
        if (rango) { bdata[b] = base + (size_t)lo * stride; bbytes[b] = (span - 1) * stride + need[b]; continue; }
#endif
        if (!stride) memcpy(dst, base, need[b]);"""
if v14 in s14 and 'sin copia intermedia' not in s14:
    s14 = s14.replace(v14, n14, 1); cambios += 1
    open(f14, 'w', encoding='utf-8').write(s14)

# 15. Texturas estables: el hash del contenido de cada textura se calculaba en cada escena (cientos de
#     texturas del estadio, leídas enteras cada fotograma: ~90 ms/s del hilo de dibujo). Si una textura
#     lleva 60 comprobaciones seguidas sin cambiar, se vuelve a comprobar cada 8 fotogramas (un cambio
#     de verdad se ve como mucho ~0,25 s tarde; las que cambian se siguen comprobando siempre).
#     PB_TEX_SIEMPRE=1 lo quita.
f15 = os.path.join(raiz, 'host', 'gpu_vk.c')
s15 = open(f15, encoding='utf-8').read()
if 'pb_estable' not in s15:
    v1 = "    int next;                               /* cadena de la tabla g_tex_bucket (índice+1) */\n"
    n1 = v1 + "    uint32_t pb_estable, pb_chk;            /* ANDROID: comprobaciones seguidas sin cambiar, fotograma de la última */\n"
    v2 = "    if (x && x->scene == g_stat_scenes) return x;\n"
    n2 = v2 + """#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (texturas estables) */
    {
        static int siempre = -1;
        if (siempre < 0) { const char *e = getenv("PB_TEX_SIEMPRE"); siempre = e && *e == '1'; }
        extern unsigned port_display_frames(void);
        if (!siempre && x && x->pb_estable >= 60 && port_display_frames() - x->pb_chk < 8) { x->scene = g_stat_scenes; return x; }
    }
#endif
"""
    v3 = "    uint32_t hash = content_hash(t);\n"
    n3 = v3 + """#ifdef __ANDROID__
    if (x) {
        extern unsigned port_display_frames(void);
        if (x->hash == hash) { if (x->pb_estable < 1000000u) x->pb_estable++; } else x->pb_estable = 0;
        x->pb_chk = port_display_frames();
    }
#endif
"""
    if v1 in s15 and v2 in s15 and v3 in s15:
        s15 = s15.replace(v1, n1, 1).replace(v2, n2, 1).replace(v3, n3, 1)
        cambios += 1
        open(f15, 'w', encoding='utf-8').write(s15)
    else:
        print('AVISO: parche 15 no aplicado')

# 16. Tirones: cuenta los fotogramas de más de 36 ms y el peor de cada intervalo de 5 s (línea
#     "[lentos]" del registro; las medias de FPS los esconden).
f16 = os.path.join(raiz, 'host', 'hle_display.c')
s16 = open(f16, encoding='utf-8').read()
v16 = """        QueryPerformanceCounter(&now);
        double dt = (double)(now.QuadPart - t0.QuadPart) / (double)f0.QuadPart;
        if (dt >= 5.0) {"""
n16 = """        QueryPerformanceCounter(&now);
        double dt = (double)(now.QuadPart - t0.QuadPart) / (double)f0.QuadPart;
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (tirones) */
        static LARGE_INTEGER pb_ult; static unsigned pb_lentos, pb_muy; static double pb_peor;
        if (pb_ult.QuadPart) {
            double ft = (double)(now.QuadPart - pb_ult.QuadPart) * 1000.0 / (double)f0.QuadPart;
            if (ft > 36.0) pb_lentos++;
            if (ft > 50.0) pb_muy++;
            if (ft > pb_peor) pb_peor = ft;
        }
        pb_ult = now;
        if (dt >= 5.0) {
            printf("[lentos] %u fotogramas > 36 ms, %u > 50 ms, peor %.0f ms (de %u)\\n", pb_lentos, pb_muy, pb_peor, g_frames - n0);
            pb_lentos = pb_muy = 0; pb_peor = 0;
        }
#endif
        if (dt >= 5.0) {"""
if v16 in s16 and '(tirones)' not in s16:
    s16 = s16.replace(v16, n16, 1); cambios += 1
    open(f16, 'w', encoding='utf-8').write(s16)

# 17. Esperas falsas por textura: antes de leer una textura se esperaba a las escenas en vuelo que
#     escriben en su memoria, calculando el tamaño como ancho x alto x 8 bytes (mucho más que la textura
#     real): chocaba con superficies vecinas y el hilo de dibujo esperaba a la GPU sin motivo (~250 ms/s
#     con 16 escenas en vuelo). Se usa el tamaño real de los datos.
f17 = os.path.join(raiz, 'host', 'gpu_vk.c')
s17 = open(f17, encoding='utf-8').read()
v17 = """    pend_overlap(t->data, t->width * t->height * 8u * (t->type == GPU_TEX_CUBE ? 6u : 1u));
    uint32_t tbytes = t->type == GPU_TEX_CUBE ? cube_face_bytes(t) * 6u : tex_data_size(t);"""
n17 = """#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (esperas falsas por textura) */
    uint32_t tbytes = t->type == GPU_TEX_CUBE ? cube_face_bytes(t) * 6u : tex_data_size(t);
    pend_overlap(t->data, tbytes ? tbytes : t->width * t->height * 8u);
#else
    pend_overlap(t->data, t->width * t->height * 8u * (t->type == GPU_TEX_CUBE ? 6u : 1u));
    uint32_t tbytes = t->type == GPU_TEX_CUBE ? cube_face_bytes(t) * 6u : tex_data_size(t);
#endif"""
if v17 in s17 and 'esperas falsas por textura' not in s17:
    s17 = s17.replace(v17, n17, 1); cambios += 1
    open(f17, 'w', encoding='utf-8').write(s17)

# 18. Traza (pruebas): PB_OVERLAP_TRAZA=1 dice qué textura espera a qué escena en pend_overlap.
f18 = os.path.join(raiz, 'host', 'gpu_vk.c')
s18 = open(f18, encoding='utf-8').read()
v18 = "        if (t && !t->resident && a < t->addr + t->gstride * t->h * g_tfmt_bpp[t->tf] && t->addr < a + n) CTXC(&g_ctx[k], 4);\n"
n18 = """        if (t && !t->resident && a < t->addr + t->gstride * t->h * g_tfmt_bpp[t->tf] && t->addr < a + n) {
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (traza de esperas por textura) */
            { static int tr = -1; static unsigned nt; if (tr < 0) tr = getenv("PB_OVERLAP_TRAZA") ? 1 : 0;
              if (tr && nt++ < 60) printf("[overlap] textura 0x%08X (%u B) espera a la escena 0x%08X %ux%u tf %d\\n", a, n, t->addr, t->w, t->h, t->tf); }
#endif
            CTXC(&g_ctx[k], 4);
        }
"""
if v18 in s18 and 'traza de esperas por textura' not in s18:
    s18 = s18.replace(v18, n18, 1); cambios += 1
    open(f18, 'w', encoding='utf-8').write(s18)

# 19. Texturas que pinta la GPU en el mismo fotograma (los cubemaps de luz de cada jugador, 8x8x6,
#     dentro de una superficie de 64x512): para leerlas se esperaba a que la GPU acabara esa escena y
#     volviera a memoria (~220 ms/s de espera en el hilo de dibujo). Si la textura ya existe, se usa la
#     del fotograma anterior (33 ms de retraso en la luz del jugador). Las nuevas siguen esperando.
#     PB_ESPERA_TEXTURAS=1 vuelve a esperar siempre.
f19 = os.path.join(raiz, 'host', 'gpu_vk.c')
s19 = open(f19, encoding='utf-8').read()
v19 = """#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (esperas falsas por textura) */
    uint32_t tbytes = t->type == GPU_TEX_CUBE ? cube_face_bytes(t) * 6u : tex_data_size(t);
"""
n19 = v19 + """    if (x && x->img) {   /* ANDROID: parches/aplicar.py (textura del fotograma anterior si la GPU aún la pinta) */
        static int espera = -1;
        if (espera < 0) { const char *e = getenv("PB_ESPERA_TEXTURAS"); espera = e && *e == '1'; }
        uint32_t a = t->data, n = tbytes ? tbytes : t->width * t->height * 8u;
        for (int k = 0; !espera && k < g_nctx; k++) {
            Target *g = g_ctx[k].busy ? g_ctx[k].tgt : NULL;
            if (g && !g->resident && a < g->addr + g->gstride * g->h * g_tfmt_bpp[g->tf] && g->addr < a + n) { x->scene = g_stat_scenes; return x; }
        }
    }
"""
if v19 in s19 and 'textura del fotograma anterior' not in s19:
    s19 = s19.replace(v19, n19, 1); cambios += 1
    open(f19, 'w', encoding='utf-8').write(s19)

# 20. Superficies que solo usa la GPU: si una superficie de al menos 128x128 se ha servido como textura
#     desde la imagen de la GPU (target_texture) y nunca se ha leído por el camino de memoria
#     (pend_overlap), deja de volver a la memoria del juego. Era sobre todo la de 960x544 de las sombras
#     de los jugadores (PlayerShadowsTarget): 2 MB por fotograma, ~10 % del hilo de dibujo en memcpy.
#     El mapa de exposición (32x32) y los cubemaps de luz (se leen de memoria) siguen igual.
#     PB_FB_MEMORIA=1 lo quita (igual que el parche 7).
f20 = os.path.join(raiz, 'host', 'gpu_vk.c')
s20 = open(f20, encoding='utf-8').read()
if 'pb_gpu' not in s20:
    reps = [
        ("    uint32_t gstride;                                         /* stride guest de su última escena */\n} Target;",
         "    uint32_t gstride;                                         /* stride guest de su última escena */\n    uint8_t pb_gpu, pb_cpu;                                   /* ANDROID: usada como textura desde la GPU / leída de memoria */\n} Target;"),
        ("#define PB_FB_SOLO_GPU(t) pb_fb_solo_gpu((t)->addr)",
         "#define PB_FB_SOLO_GPU(t) (pb_fb_solo_gpu((t)->addr) || (pb_fb_solo_gpu(0xFFFFFFFFu) >= 0 && (t)->pb_gpu && !(t)->pb_cpu && (t)->w * (t)->h >= 16384u && !getenv(\"PB_FB_MEMORIA\")))"),
        ("        if (!g->resident && lineal_mem) { if (g->pend) CTXC(&g_ctx[g->pend - 1], 0); return NULL; }\n",
         "        if (!g->resident && lineal_mem) { if (g->pend) CTXC(&g_ctx[g->pend - 1], 0); return NULL; }\n#ifdef __ANDROID__\n        g->pb_gpu = 1;   /* ANDROID: parches/aplicar.py (superficies que solo usa la GPU) */\n#endif\n"),
        ("        if (t && !t->resident && a < t->addr + t->gstride * t->h * g_tfmt_bpp[t->tf] && t->addr < a + n) {\n",
         "        if (t && !t->resident && a < t->addr + t->gstride * t->h * g_tfmt_bpp[t->tf] && t->addr < a + n) {\n#ifdef __ANDROID__\n            t->pb_cpu = 1;\n#endif\n"),
    ]
    ok = all(v in s20 for v, n in reps)
    if ok:
        for v, n in reps: s20 = s20.replace(v, n, 1)
        cambios += 1
        open(f20, 'w', encoding='utf-8').write(s20)
    else:
        print('AVISO: parche 20 no aplicado:', [v[:50] for v, n in reps if v not in s20])


# 21. Caché de vértices entre fotogramas. Cada dibujo copiaba sus vértices al búfer de la escena (~10 %
#     del hilo de dibujo en memcpy), aunque casi todos son fijos (estadio; jugadores: el esqueleto va en
#     la GPU). Ahora cada trozo (puntero, bytes) se guarda en un búfer persistente de 64 MB:
#       - si sigue igual (hash) se reutiliza; tras 8 comprobaciones iguales solo se mira cada 8 fotogramas;
#       - si cambia, se escribe en sitio nuevo (nunca encima de lo que la GPU puede estar leyendo);
#       - si cambia 3 veces se marca dinámico y va por el camino de siempre;
#       - si el búfer se llena, se esperan las escenas en vuelo y se empieza de cero.
#     PB_SIN_CACHE_VERTICES=1 lo quita.
f21 = os.path.join(raiz, 'host', 'gpu_vk.c')
s21 = open(f21, encoding='utf-8').read()
if 'vc_busca' not in s21:
    defs = r"""
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (caché de vértices entre fotogramas) */
#define VC_SIZE (64u << 20)
#define VC_ENT  16384
typedef struct { const uint8_t *p; uint32_t n, off, hash, estable, chk, gen, cambios; uint8_t dinamico; } VcEnt;
static Buffer g_vc;
static uint32_t g_vc_off, g_vc_gen = 1;
static int g_vc_lleno;
/* Al empezar una escena (antes de ningún dibujo): si se llenó, esperar las escenas en vuelo y empezar de cero. */
static void vc_inicio_escena(void) { if (g_vc_lleno) { ctx_complete_all(); g_vc_gen++; g_vc_off = 0; g_vc_lleno = 0; } }
static int g_vc_on = -1;
static VcEnt g_vce[VC_ENT];
unsigned long g_vc_si, g_vc_no, g_vc_din;
static uint32_t vc_hash(const uint8_t *p, uint32_t n) {
    uint64_t h = 0x9E3779B97F4A7C15ull ^ n;
    uint32_t i = 0;
    for (; i + 8 <= n; i += 8) { uint64_t w; memcpy(&w, p + i, 8); h = (h ^ w) * 0x100000001B3ull; h ^= h >> 29; }
    for (; i < n; i++) h = (h ^ p[i]) * 0x100000001B3ull;
    return (uint32_t)(h ^ (h >> 32));
}
static int vc_copia(VcEnt *e, const uint8_t *p, uint32_t n) {
    uint32_t off = (g_vc_off + 15u) & ~15u;
    if (off + n > VC_SIZE) { g_vc_lleno = 1; return 0; }   /* lleno: se vacía al empezar la escena siguiente */
    memcpy((uint8_t *)g_vc.ptr + off, p, n);
    e->off = off; e->gen = g_vc_gen; g_vc_off = off + n;
    return 1;
}
static int vc_busca(const uint8_t *p, uint32_t n, VkBuffer *buf, VkDeviceSize *off) {
    if (g_vc_on < 0) {
        const char *ev = getenv("PB_SIN_CACHE_VERTICES");
        g_vc_on = !(ev && *ev == '1') && buffer_new(&g_vc, VC_SIZE, VK_BUFFER_USAGE_VERTEX_BUFFER_BIT);
        printf("[vcache] caché de vértices: %s\n", g_vc_on ? "sí" : "no");
    }
    if (!g_vc_on || n < 256) return 0;   /* trozos pequeños: copiar es más barato */
    { static unsigned long nn; if (++nn % 60000 == 0) printf("[vcache] aciertos %lu, copias %lu, dinamicos %lu, usado %u KB\n", g_vc_si, g_vc_no, g_vc_din, g_vc_off >> 10); }
    extern unsigned port_display_frames(void);
    uint32_t fr = port_display_frames();
    uint32_t h = (uint32_t)((((uintptr_t)p >> 4) ^ n * 2654435761u) * 0x9E3779B1u) & (VC_ENT - 1);
    VcEnt *e = NULL, *libre = NULL;
    for (int k = 0; k < 8; k++) {
        VcEnt *c = &g_vce[(h + (uint32_t)k) & (VC_ENT - 1)];
        if (c->p == p && c->n == n) { e = c; break; }
        if (!c->p && !libre) libre = c;
    }
    if (!e) {
        if (!libre) libre = &g_vce[h];   /* sustituir */
        e = libre; memset(e, 0, sizeof(*e)); e->p = p; e->n = n;
        e->hash = vc_hash(p, n); e->chk = fr;
        if (!vc_copia(e, p, n)) { e->p = NULL; return 0; }
        g_vc_no++;
        *buf = g_vc.buf; *off = e->off; return 1;
    }
    if (e->dinamico) { g_vc_din++; return 0; }
    if (e->gen == g_vc_gen && e->estable >= 8 && fr - e->chk < 8) { g_vc_si++; *buf = g_vc.buf; *off = e->off; return 1; }
    uint32_t x = vc_hash(p, n);
    e->chk = fr;
    if (x == e->hash && e->gen == g_vc_gen) { e->estable++; g_vc_si++; *buf = g_vc.buf; *off = e->off; return 1; }
    if (x != e->hash) { e->hash = x; e->estable = 0; if (++e->cambios >= 3) { e->dinamico = 1; g_vc_din++; return 0; } }
    if (!vc_copia(e, p, n)) return 0;
    g_vc_no++;
    *buf = g_vc.buf; *off = e->off; return 1;
}
#endif
"""
    ancla = "static void draw_v3k_x(const GpuDraw *d, int vsm, int fsm, uint32_t nloc, uint32_t uint_mask, const float *verts, uint32_t nv,\n                       const uint32_t *idx"
    v2 = """        for (uint32_t b = 0; b < lay->nbind; b++) {
            memcpy((uint8_t *)g_vb.ptr + o, bdata[b], bbytes[b]);
            bbufs[b] = g_vb.buf; boffs[b] = o;
            o += (bbytes[b] + 15u) & ~15u;
        }"""
    n2 = """        for (uint32_t b = 0; b < lay->nbind; b++) {
#ifdef __ANDROID__
            if (vc_busca(bdata[b], bbytes[b], &bbufs[b], &boffs[b])) { o += (bbytes[b] + 15u) & ~15u; continue; }
#endif
            memcpy((uint8_t *)g_vb.ptr + o, bdata[b], bbytes[b]);
            bbufs[b] = g_vb.buf; boffs[b] = o;
            o += (bbytes[b] + 15u) & ~15u;
        }"""
    # la definición de draw_v3k_x: la segunda aparición (la primera es el prototipo de gpu_draw_v3k_crudo)
    i = s21.find(ancla)
    j = s21.find(ancla, i + 1)
    k = j if j >= 0 else i
    v3 = """    EnterCriticalSection(&g_cs);
    if (!white_texture()) { LeaveCriticalSection(&g_cs); return; }
    int tf = tfmt_from_gxm(gxm_format);
"""
    n3 = """    EnterCriticalSection(&g_cs);
    if (!white_texture()) { LeaveCriticalSection(&g_cs); return; }
#ifdef __ANDROID__
    vc_inicio_escena();
#endif
    int tf = tfmt_from_gxm(gxm_format);
"""
    if k >= 0 and v2 in s21 and v3 in s21:
        s21 = s21[:k] + defs + s21[k:]
        s21 = s21.replace(v2, n2, 1)
        # vc_inicio_escena se usa en gpu_scene_begin (antes de draw_v3k_x): prototipo arriba
        s21 = s21.replace(v3, n3, 1)
        s21 = s21.replace("""#define PB_FB_SOLO_GPU(t) 0
#endif
""", """#define PB_FB_SOLO_GPU(t) 0
#endif
#ifdef __ANDROID__
static void vc_inicio_escena(void);
#endif
""", 1)
        cambios += 1
        open(f21, 'w', encoding='utf-8').write(s21)
    else:
        print('AVISO: parche 21 no aplicado', k, v2 in s21)

# 22. ADPF: el limitador de FPS informa cada fotograma del trabajo real (desde que despertó hasta que
#     va a dormir) a adpf_android.c, que se lo pasa al sistema (objetivo 33,3 ms).
f22 = os.path.join(raiz, 'host', 'hle_display.c')
s22 = open(f22, encoding='utf-8').read()
v22a = """        LARGE_INTEGER now;
        QueryPerformanceCounter(&now);
        double t = now.QuadPart / f, plazo = g_qpc_last.QuadPart / f + target;"""
n22a = """        LARGE_INTEGER now;
        QueryPerformanceCounter(&now);
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (ADPF) */
        static LARGE_INTEGER pb_desp;
        if (pb_desp.QuadPart) { extern void pb_adpf_trabajo(long long ns); pb_adpf_trabajo((long long)((double)(now.QuadPart - pb_desp.QuadPart) * 1e9 / f)); }
#endif
        double t = now.QuadPart / f, plazo = g_qpc_last.QuadPart / f + target;"""
v22b = """        } else {
            g_qpc_last.QuadPart = (LONGLONG)(plazo * f);
        }
    }
"""
n22b = """        } else {
            g_qpc_last.QuadPart = (LONGLONG)(plazo * f);
        }
#ifdef __ANDROID__
        QueryPerformanceCounter(&pb_desp);
#endif
    }
"""
if v22a in s22 and v22b in s22 and '(ADPF)' not in s22:
    s22 = s22.replace(v22a, n22a, 1).replace(v22b, n22b, 1); cambios += 1
    open(f22, 'w', encoding='utf-8').write(s22)
elif '(ADPF)' not in s22:
    print('AVISO: parche 22 no aplicado', v22a in s22, v22b in s22)

# 23. Hilo GPU. El hilo de dibujo del juego («Display Engine») hacía todo: código del juego, traducir
#     cada dibujo y además grabar las órdenes de Vulkan (texturas, descriptores, driver de Adreno), ~24 ms
#     de cada 33 y más en las jugadas pesadas (bajadas a 20 FPS). Ahora los dibujos (gpu_draw_v3k y
#     gpu_draw_v3k_crudo) van a una cola con copia de sus datos y otro hilo («GPU Hilo») graba Vulkan en
#     paralelo. Empezar/terminar escena, presentar y sincronizar vacían antes la cola y se hacen en el
#     acto (al terminar la escena todo está grabado: el juego ya puede reutilizar su memoria, como con la
#     GPU de verdad). Los vértices se resuelven en el hilo de dibujo con la caché del parche 21 (los que
#     no están en caché se copian a la cola). [android] hilo_gpu=0 o PB_HILO_GPU=0 lo quita.
f23 = os.path.join(raiz, 'host', 'gpu_vk.c')
s23 = open(f23, encoding='utf-8').read()
if 'gpu_scene_begin_impl' not in s23:
    renombres = r"""
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (hilo GPU): las funciones públicas pasan a *_impl */
#define gpu_scene_begin gpu_scene_begin_impl
#define gpu_scene_depth gpu_scene_depth_impl
#define gpu_scene_end gpu_scene_end_impl
#define gpu_draw_v3k_crudo gpu_draw_v3k_crudo_impl
#define gpu_draw_v3k gpu_draw_v3k_impl
#define gpu_draw gpu_draw_impl
#define gpu_draw_prog gpu_draw_prog_impl
#define gpu_present gpu_present_impl
#define gpu_sync_all gpu_sync_all_impl
#define gpu_sync_all_m gpu_sync_all_m_impl
void gpu_scene_depth(uint32_t depth_addr);
void gpu_scene_begin(uint32_t color_addr, uint32_t width, uint32_t height, uint32_t stride, int load_ds, uint32_t gxm_format,
                     uint32_t surf_type, uint32_t rw, uint32_t rh);
void gpu_draw(const GpuDraw *d, const GpuVertex *v, uint32_t nv, const uint32_t *idx, uint32_t ni);
void gpu_scene_end(void);
void gpu_draw_prog(const GpuDraw *d, int vsm, int fsm, uint32_t nattr, const float *verts, uint32_t nv,
                   const uint32_t *idx, uint32_t ni, const uint32_t *mem, uint32_t memwords, uint32_t vsa, uint32_t fsa,
                   const GpuTexture *const tex[16]);
void gpu_draw_v3k(const GpuDraw *d, int vsm, int fsm, uint32_t nloc, uint32_t uint_mask, const float *verts, uint32_t nv,
                  const uint32_t *idx, uint32_t ni, const void *vinfo, uint32_t vinfo_bytes, const void *finfo,
                  uint32_t finfo_bytes, const void *vdata, uint32_t vbytes_data, const void *fdata, uint32_t fbytes_data,
                  const float viewport[4], const GpuTexture *const tex[16]);
void gpu_draw_v3k_crudo(const GpuDraw *d, int vsm, int fsm, uint32_t nloc, const GpuVLayout *lay,
                        const uint8_t *const bdata[GPU_VLAY_MAXB], const uint32_t bbytes[GPU_VLAY_MAXB], uint32_t ninst,
                        uint32_t nv, const uint32_t *idx, uint32_t ni, const void *vinfo, uint32_t vinfo_bytes,
                        const void *finfo, uint32_t finfo_bytes, const void *vdata, uint32_t vbytes_data,
                        const void *fdata, uint32_t fbytes_data, const float viewport[4], const GpuTexture *const tex[16]);
void gpu_present(uint32_t addr, uint32_t width, uint32_t height, uint32_t stride);
void gpu_sync_all(void);
void gpu_sync_all_m(int motivo);
/* El hilo GPU pasa los búferes de vértices ya resueltos (caché) a draw_v3k_x. */
static int g_pre_activo;
static VkBuffer g_pre_buf[GPU_VLAY_MAXB];
static VkDeviceSize g_pre_off[GPU_VLAY_MAXB];
#endif
"""
    ancla = '#include "gpu.h"\n'
    v_loop = "            if (vc_busca(bdata[b], bbytes[b], &bbufs[b], &boffs[b])) { o += (bbytes[b] + 15u) & ~15u; continue; }\n"
    n_loop = """            if (g_pre_activo) {   /* hilo GPU: la caché ya se consultó en el hilo de dibujo */
                if (g_pre_buf[b]) { bbufs[b] = g_pre_buf[b]; boffs[b] = g_pre_off[b]; o += (bbytes[b] + 15u) & ~15u; continue; }
            } else if (vc_busca(bdata[b], bbytes[b], &bbufs[b], &boffs[b])) { o += (bbytes[b] + 15u) & ~15u; continue; }
"""
    final = r"""
#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (hilo GPU): cola de órdenes y funciones públicas */
#undef gpu_scene_begin
#undef gpu_scene_depth
#undef gpu_scene_end
#undef gpu_draw_v3k_crudo
#undef gpu_draw_v3k
#undef gpu_draw
#undef gpu_draw_prog
#undef gpu_present
#undef gpu_sync_all
#undef gpu_sync_all_m
#include <pthread.h>
#define CQ_SIZE (48u << 20)
enum { CQ_SALTO = 1, CQ_CRUDO = 2, CQ_V3K = 3 };
typedef struct {
    uint32_t tipo, bytes;
    GpuDraw d;
    int vsm, fsm;
    uint32_t nloc, uint_mask, ninst, nv, ni;
    uint32_t vinfo_bytes, finfo_bytes, vbytes_data, fbytes_data, verts_bytes;
    GpuVLayout lay;
    VkBuffer pbuf[GPU_VLAY_MAXB];
    VkDeviceSize poff[GPU_VLAY_MAXB];
    uint32_t bbytes[GPU_VLAY_MAXB], o_vb[GPU_VLAY_MAXB];
    uint32_t o_idx, o_vinfo, o_finfo, o_vdata, o_fdata, o_verts;
    float viewport[4];
    uint32_t texmask;
    GpuTexture tex[16];
} CqDraw;
static uint8_t *g_cq;
static size_t g_cq_head, g_cq_tail;
static pthread_mutex_t g_cq_mx = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_cq_cw = PTHREAD_COND_INITIALIZER, g_cq_cp = PTHREAD_COND_INITIALIZER;
static int g_cq_on = -1, g_cq_w_espera, g_cq_p_espera;
unsigned long g_cq_dibujos, g_cq_esperas;

static void cq_ejecuta(CqDraw *r) {
    const uint8_t *base = (const uint8_t *)r;
    const GpuTexture *tp[16];
    for (int u = 0; u < 16; u++) tp[u] = (r->texmask >> u & 1) ? &r->tex[u] : NULL;
    if (r->tipo == CQ_CRUDO) {
        const uint8_t *bd[GPU_VLAY_MAXB];
        for (uint32_t b = 0; b < GPU_VLAY_MAXB; b++) {
            g_pre_buf[b] = r->pbuf[b]; g_pre_off[b] = r->poff[b];
            bd[b] = r->pbuf[b] ? NULL : base + r->o_vb[b];
        }
        g_pre_activo = 1;
        gpu_draw_v3k_crudo_impl(&r->d, r->vsm, r->fsm, r->nloc, &r->lay, bd, r->bbytes, r->ninst, r->nv,
                                (const uint32_t *)(base + r->o_idx), r->ni, base + r->o_vinfo, r->vinfo_bytes,
                                base + r->o_finfo, r->finfo_bytes, base + r->o_vdata, r->vbytes_data,
                                base + r->o_fdata, r->fbytes_data, r->viewport, tp);
        g_pre_activo = 0;
    } else if (r->tipo == CQ_V3K) {
        gpu_draw_v3k_impl(&r->d, r->vsm, r->fsm, r->nloc, r->uint_mask, (const float *)(base + r->o_verts), r->nv,
                          (const uint32_t *)(base + r->o_idx), r->ni, base + r->o_vinfo, r->vinfo_bytes,
                          base + r->o_finfo, r->finfo_bytes, base + r->o_vdata, r->vbytes_data,
                          base + r->o_fdata, r->fbytes_data, r->viewport, tp);
    }
}
static void *cq_hilo(void *x) {
    (void)x;
    pthread_setname_np(pthread_self(), "GPU Hilo");
    { extern void pb_afinidad_nombre(const char *); pb_afinidad_nombre("GPU Hilo"); }
    { extern void pb_adpf_registra(int, pid_t); pb_adpf_registra(2, gettid()); }
    for (;;) {
        pthread_mutex_lock(&g_cq_mx);
        while (g_cq_head == g_cq_tail) {
            if (g_cq_p_espera) pthread_cond_signal(&g_cq_cp);
            g_cq_w_espera = 1; pthread_cond_wait(&g_cq_cw, &g_cq_mx); g_cq_w_espera = 0;
        }
        size_t t = g_cq_tail;
        pthread_mutex_unlock(&g_cq_mx);
        CqDraw *r = (CqDraw *)(g_cq + t);
        size_t sig = r->tipo == CQ_SALTO ? 0 : t + r->bytes;
        if (r->tipo != CQ_SALTO) cq_ejecuta(r);
        pthread_mutex_lock(&g_cq_mx);
        g_cq_tail = sig;
        if (g_cq_p_espera) pthread_cond_signal(&g_cq_cp);
        pthread_mutex_unlock(&g_cq_mx);
    }
    return NULL;
}
static int cq_activo(void) {
    if (g_cq_on < 0) {
        const char *e = getenv("PB_HILO_GPU");
        g_cq_on = e && *e ? *e != '0' : launcher_ini_int("android", "hilo_gpu", 1);
        if (g_cq_on) {
            g_cq = (uint8_t *)malloc(CQ_SIZE);
            pthread_t th;
            if (!g_cq || pthread_create(&th, NULL, cq_hilo, NULL) != 0) { free(g_cq); g_cq = NULL; g_cq_on = 0; }
            else pthread_detach(th);
        }
        printf("[hilo_gpu] %s\n", g_cq_on ? "sí: los dibujos se graban en otro hilo" : "no");
    }
    return g_cq_on;
}
double g_cq_espera_s;   /* tiempo que el hilo de dibujo espera a la cola (trazador de fotogramas) */
static void cq_vacia(void) {
    if (g_cq_on <= 0 || g_pb_soy_gpu) return;   /* en el propio hilo GPU: nunca esperarse a sí mismo */
    if (g_cq_head == g_cq_tail) return;
    LARGE_INTEGER qa, qb, qf; QueryPerformanceCounter(&qa);
    pthread_mutex_lock(&g_cq_mx);
    while (g_cq_head != g_cq_tail) { g_cq_p_espera = 1; g_cq_esperas++; pthread_cond_wait(&g_cq_cp, &g_cq_mx); g_cq_p_espera = 0; }
    pthread_mutex_unlock(&g_cq_mx);
    QueryPerformanceCounter(&qb); QueryPerformanceFrequency(&qf);
    g_cq_espera_s += (double)(qb.QuadPart - qa.QuadPart) / (double)qf.QuadPart;
}
/* Reserva R bytes contiguos en la cola (espera si está llena). */
static uint8_t *cq_reserva(size_t R) {
    pthread_mutex_lock(&g_cq_mx);
    for (;;) {
        size_t h = g_cq_head, t = g_cq_tail;
        if (h >= t) {
            if (CQ_SIZE - h >= R + 64) { pthread_mutex_unlock(&g_cq_mx); return g_cq + h; }
            if (t > R) { ((CqDraw *)(g_cq + h))->tipo = CQ_SALTO; g_cq_head = 0; if (g_cq_w_espera) pthread_cond_signal(&g_cq_cw); continue; }
        } else if (t - h > R + 64) { pthread_mutex_unlock(&g_cq_mx); return g_cq + h; }
        g_cq_p_espera = 1; g_cq_esperas++; pthread_cond_wait(&g_cq_cp, &g_cq_mx); g_cq_p_espera = 0;
    }
}
static void cq_publica(uint8_t *p, size_t R) {
    pthread_mutex_lock(&g_cq_mx);
    g_cq_head = (size_t)(p - g_cq) + R;
    g_cq_dibujos++;
    if (g_cq_w_espera) pthread_cond_signal(&g_cq_cw);
    pthread_mutex_unlock(&g_cq_mx);
}
#define CQ_AL(x) (((x) + 15u) & ~(size_t)15u)
static uint8_t *cq_nuevo(int tipo, const GpuDraw *d, int vsm, int fsm, uint32_t nloc, const uint32_t *idx, uint32_t ni,
                         const void *vinfo, uint32_t vib, const void *finfo, uint32_t fib, const void *vdata, uint32_t vdb,
                         const void *fdata, uint32_t fdb, const float viewport[4], const GpuTexture *const tex[16],
                         size_t extra, size_t *R_out) {
    size_t o = CQ_AL(sizeof(CqDraw));
    size_t o_idx = o; o += CQ_AL((size_t)ni * 4u);
    size_t o_vi = o; o += CQ_AL(vib);
    size_t o_fi = o; o += CQ_AL(fib);
    size_t o_vd = o; o += CQ_AL(vdb);
    size_t o_fd = o; o += CQ_AL(fdb);
    size_t o_ex = o; o += CQ_AL(extra);
    uint8_t *p = cq_reserva(o);
    CqDraw *r = (CqDraw *)p;
    r->tipo = (uint32_t)tipo; r->bytes = (uint32_t)o;
    r->d = *d; r->vsm = vsm; r->fsm = fsm; r->nloc = nloc; r->ni = ni;
    r->vinfo_bytes = vib; r->finfo_bytes = fib; r->vbytes_data = vdb; r->fbytes_data = fdb;
    r->o_idx = (uint32_t)o_idx; r->o_vinfo = (uint32_t)o_vi; r->o_finfo = (uint32_t)o_fi;
    r->o_vdata = (uint32_t)o_vd; r->o_fdata = (uint32_t)o_fd; r->o_verts = (uint32_t)o_ex;
    if (ni) memcpy(p + o_idx, idx, (size_t)ni * 4u);
    if (vib) memcpy(p + o_vi, vinfo, vib);
    if (fib) memcpy(p + o_fi, finfo, fib);
    if (vdb && vdata) memcpy(p + o_vd, vdata, vdb);
    if (fdb && fdata) memcpy(p + o_fd, fdata, fdb);
    memcpy(r->viewport, viewport, sizeof(r->viewport));
    r->texmask = 0;
    for (int u = 0; u < 16; u++) if (tex && tex[u]) { r->texmask |= 1u << u; r->tex[u] = *tex[u]; }
    *R_out = o;
    return p;
}

void gpu_scene_depth(uint32_t a) { cq_vacia(); gpu_scene_depth_impl(a); }
void gpu_scene_begin(uint32_t color_addr, uint32_t width, uint32_t height, uint32_t stride, int load_ds, uint32_t gxm_format,
                     uint32_t surf_type, uint32_t rw, uint32_t rh) {
    cq_vacia(); gpu_scene_begin_impl(color_addr, width, height, stride, load_ds, gxm_format, surf_type, rw, rh);
}
void gpu_scene_end(void) { cq_vacia(); gpu_scene_end_impl(); }
void gpu_draw(const GpuDraw *d, const GpuVertex *v, uint32_t nv, const uint32_t *idx, uint32_t ni) { cq_vacia(); gpu_draw_impl(d, v, nv, idx, ni); }
void gpu_draw_prog(const GpuDraw *d, int vsm, int fsm, uint32_t nattr, const float *verts, uint32_t nv,
                   const uint32_t *idx, uint32_t ni, const uint32_t *mem, uint32_t memwords, uint32_t vsa, uint32_t fsa,
                   const GpuTexture *const tex[16]) {
    cq_vacia(); gpu_draw_prog_impl(d, vsm, fsm, nattr, verts, nv, idx, ni, mem, memwords, vsa, fsa, tex);
}
void gpu_present(uint32_t addr, uint32_t width, uint32_t height, uint32_t stride) { cq_vacia(); gpu_present_impl(addr, width, height, stride); }
void gpu_sync_all(void) { cq_vacia(); gpu_sync_all_impl(); }
void gpu_sync_all_m(int motivo) { cq_vacia(); gpu_sync_all_m_impl(motivo); }

void gpu_draw_v3k(const GpuDraw *d, int vsm, int fsm, uint32_t nloc, uint32_t uint_mask, const float *verts, uint32_t nv,
                  const uint32_t *idx, uint32_t ni, const void *vinfo, uint32_t vinfo_bytes, const void *finfo,
                  uint32_t finfo_bytes, const void *vdata, uint32_t vbytes_data, const void *fdata, uint32_t fbytes_data,
                  const float viewport[4], const GpuTexture *const tex[16]) {
    if (g_pb_soy_gpu || !cq_activo() || !g_ok || !(pb_async_activo() ? g_pb_en_escena : g_cur != NULL)) {
        cq_vacia();
        gpu_draw_v3k_impl(d, vsm, fsm, nloc, uint_mask, verts, nv, idx, ni, vinfo, vinfo_bytes, finfo, finfo_bytes, vdata,
                          vbytes_data, fdata, fbytes_data, viewport, tex);
        return;
    }
    size_t vb = (size_t)nv * 16u * (nloc ? nloc : 1u), R;
    uint8_t *p = cq_nuevo(CQ_V3K, d, vsm, fsm, nloc, idx, ni, vinfo, vinfo_bytes, finfo, finfo_bytes, vdata, vbytes_data,
                          fdata, fbytes_data, viewport, tex, vb, &R);
    CqDraw *r = (CqDraw *)p;
    r->uint_mask = uint_mask; r->nv = nv; r->verts_bytes = (uint32_t)vb;
    if (vb && verts) memcpy(p + r->o_verts, verts, vb);
    cq_publica(p, R);
}

void gpu_draw_v3k_crudo(const GpuDraw *d, int vsm, int fsm, uint32_t nloc, const GpuVLayout *lay,
                        const uint8_t *const bdata[GPU_VLAY_MAXB], const uint32_t bbytes[GPU_VLAY_MAXB], uint32_t ninst,
                        uint32_t nv, const uint32_t *idx, uint32_t ni, const void *vinfo, uint32_t vinfo_bytes,
                        const void *finfo, uint32_t finfo_bytes, const void *vdata, uint32_t vbytes_data,
                        const void *fdata, uint32_t fbytes_data, const float viewport[4], const GpuTexture *const tex[16]) {
    if (g_pb_soy_gpu || !cq_activo() || !g_ok || !(pb_async_activo() ? g_pb_en_escena : g_cur != NULL) || !lay) {
        cq_vacia();
        gpu_draw_v3k_crudo_impl(d, vsm, fsm, nloc, lay, bdata, bbytes, ninst, nv, idx, ni, vinfo, vinfo_bytes, finfo,
                                finfo_bytes, vdata, vbytes_data, fdata, fbytes_data, viewport, tex);
        return;
    }
    /* vértices: la caché (en este hilo); lo que no está en caché se copia a la cola */
    VkBuffer pb[GPU_VLAY_MAXB]; VkDeviceSize po[GPU_VLAY_MAXB]; size_t extra = 0;
    for (uint32_t b = 0; b < GPU_VLAY_MAXB; b++) {
        pb[b] = VK_NULL_HANDLE; po[b] = 0;
        if (b >= lay->nbind) continue;
        if (!vc_busca(bdata[b], bbytes[b], &pb[b], &po[b])) { pb[b] = VK_NULL_HANDLE; extra += CQ_AL(bbytes[b]); }
    }
    size_t R;
    uint8_t *p = cq_nuevo(CQ_CRUDO, d, vsm, fsm, nloc, idx, ni, vinfo, vinfo_bytes, finfo, finfo_bytes, vdata, vbytes_data,
                          fdata, fbytes_data, viewport, tex, extra, &R);
    CqDraw *r = (CqDraw *)p;
    r->lay = *lay; r->ninst = ninst; r->nv = nv;
    size_t o = r->o_verts;
    for (uint32_t b = 0; b < GPU_VLAY_MAXB; b++) {
        r->pbuf[b] = pb[b]; r->poff[b] = po[b]; r->bbytes[b] = b < lay->nbind ? bbytes[b] : 0; r->o_vb[b] = 0;
        if (b < lay->nbind && !pb[b]) { r->o_vb[b] = (uint32_t)o; memcpy(p + o, bdata[b], bbytes[b]); o += CQ_AL(bbytes[b]); }
    }
    cq_publica(p, R);
}
#endif
"""
    if ancla in s23 and v_loop in s23:
        s23 = s23.replace(ancla, ancla + renombres, 1).replace(v_loop, n_loop, 1) + final
        cambios += 1
        open(f23, 'w', encoding='utf-8').write(s23)
    else:
        print('AVISO: parche 23 no aplicado', ancla in s23, v_loop in s23)

# 24. Traza de sceGxmFinish: cuántas veces lo llama el juego, cuánto se espera y desde dónde (línea
#     "[finish]" cada 5 s, junto a "[lentos]").
f24 = os.path.join(raiz, 'host', 'gxm.c')
s24 = open(f24, encoding='utf-8').read()
v24 = "void vita_hle_sceGxmFinish(void) { gpu_sync_all_m(7); r0 = GXM_OK; }\n"
n24 = """#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (traza de sceGxmFinish) */
unsigned g_pb_finish_n; double g_pb_finish_ms, g_pb_finish_max; uint32_t g_pb_finish_lr;
void vita_hle_sceGxmFinish(void) {
    LARGE_INTEGER f, a, b; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&a);
    uint32_t quien = lr;
    gpu_sync_all_m(7);
    QueryPerformanceCounter(&b);
    double ms = (double)(b.QuadPart - a.QuadPart) * 1000.0 / (double)f.QuadPart;
    g_pb_finish_n++; g_pb_finish_ms += ms; if (ms > g_pb_finish_max) { g_pb_finish_max = ms; g_pb_finish_lr = quien; }
    r0 = GXM_OK;
}
#else
void vita_hle_sceGxmFinish(void) { gpu_sync_all_m(7); r0 = GXM_OK; }
#endif
"""
if v24 in s24 and 'traza de sceGxmFinish' not in s24:
    s24 = s24.replace(v24, n24, 1); cambios += 1
    open(f24, 'w', encoding='utf-8').write(s24)
f24b = os.path.join(raiz, 'host', 'hle_display.c')
s24b = open(f24b, encoding='utf-8').read()
v24b = """            pb_lentos = pb_muy = 0; pb_peor = 0;"""
n24b = """            { extern unsigned g_pb_finish_n; extern double g_pb_finish_ms, g_pb_finish_max; extern uint32_t g_pb_finish_lr;
              printf("[finish] %u llamadas, %.0f ms en total, la peor %.1f ms (desde 0x%08X)\\n", g_pb_finish_n, g_pb_finish_ms, g_pb_finish_max, g_pb_finish_lr);
              g_pb_finish_n = 0; g_pb_finish_ms = 0; g_pb_finish_max = 0; }
            pb_lentos = pb_muy = 0; pb_peor = 0;"""
if v24b in s24b and '[finish]' not in s24b:
    s24b = s24b.replace(v24b, n24b, 1); cambios += 1
    open(f24b, 'w', encoding='utf-8').write(s24b)

# 25. Trazador de fotogramas lentos: para cada fotograma de más de 38 ms escribe el tiempo de CPU de los
#     hilos principal, «Display Engine» y «GPU Hilo» en ese fotograma, y cuánto esperó el hilo de dibujo a
#     la cola del hilo GPU y a la GPU (línea "[lento]", como mucho 80 por partida).
f25 = os.path.join(raiz, 'host', 'hle_display.c')
s25 = open(f25, encoding='utf-8').read()
v25 = """            if (ft > 36.0) pb_lentos++;"""
n25 = """            {   /* ANDROID: parches/aplicar.py (trazador de fotogramas lentos) */
                extern double pb_cpu_hilo(int quien); extern double g_cq_espera_s; extern double g_prof_wait;
                static double c0[3], q0, w0; static unsigned nlento;
                double c[3]; for (int k = 0; k < 3; k++) c[k] = pb_cpu_hilo(k);
                if (ft > 38.0 && c0[1] > 0 && g_frames > 3300 && nlento++ < 80)
                    printf("[lento] %.1f ms: CPU principal %.1f, dibujo %.1f, hilo GPU %.1f | dibujo espera cola %.1f, GPU %.1f ms\\n", ft,
                           (c[0] - c0[0]) * 1000.0, (c[1] - c0[1]) * 1000.0, (c[2] - c0[2]) * 1000.0,
                           (g_cq_espera_s - q0) * 1000.0, (g_prof_wait - w0) * 1000.0);
                for (int k = 0; k < 3; k++) c0[k] = c[k];
                q0 = g_cq_espera_s; w0 = g_prof_wait;
            }
            if (ft > 36.0) pb_lentos++;"""
if v25 in s25 and 'trazador de fotogramas lentos' not in s25:
    s25 = s25.replace(v25, n25, 1); cambios += 1
    open(f25, 'w', encoding='utf-8').write(s25)

# 26. Hilo GPU totalmente asíncrono. Con el parche 23 el hilo de dibujo vaciaba la cola al empezar y al
#     terminar cada escena y al presentar: esperaba 3-12 ms por fotograma al hilo GPU y además hacía él
#     el envío a la GPU (gpu_scene_end ~6 %). Ahora empezar/terminar escena, profundidad y presentar
#     también van a la cola, en orden. El hilo de dibujo solo espera si va más de un fotograma por
#     delante (tope de retraso para los controles), en sceGxmFinish y cuando la CPU necesita la memoria.
#     Lo que el hilo de dibujo consulta durante la escena (superficie actual, F16, raw16) sale de una copia
#     propia. PB_GPU_ASINCRONO=0 vuelve al parche 23.
f26 = os.path.join(raiz, 'host', 'gpu_vk.c')
s26 = open(f26, encoding='utf-8').read()
if 'CQ_BEGIN' not in s26:
    reps = []
    # a) la caché de vértices no se reinicia en el hilo GPU cuando la cola es asíncrona (lo hace el de dibujo)
    reps.append(("""#ifdef __ANDROID__
    vc_inicio_escena();
#endif
""", """#ifdef __ANDROID__
    if (!pb_async_activo()) vc_inicio_escena();
#endif
"""))
    reps.append(("""#ifdef __ANDROID__
static void vc_inicio_escena(void);
#endif
""", """#ifdef __ANDROID__
static void vc_inicio_escena(void);
static int pb_async_activo(void);
#endif
"""))
    # b) tipos nuevos de orden
    reps.append(("enum { CQ_SALTO = 1, CQ_CRUDO = 2, CQ_V3K = 3 };",
                 "enum { CQ_SALTO = 1, CQ_CRUDO = 2, CQ_V3K = 3, CQ_BEGIN = 4, CQ_END = 5, CQ_DEPTH = 6, CQ_PRESENT = 7, CQ_WANTRAW = 8 };\n"
                 "typedef struct { uint32_t tipo, bytes; uint32_t a[9]; } CqSimple;\n"
                 "static volatile unsigned g_cq_pres_enc, g_cq_pres_hecho;   /* presentaciones encoladas / hechas */"))
    # c) ejecutar las órdenes nuevas en el hilo GPU
    reps.append(("""        if (r->tipo != CQ_SALTO) cq_ejecuta(r);""",
"""        if (r->tipo == CQ_CRUDO || r->tipo == CQ_V3K) cq_ejecuta(r);
        else if (r->tipo != CQ_SALTO) {
            const CqSimple *q = (const CqSimple *)r;
            switch (q->tipo) {
            case CQ_BEGIN: gpu_scene_begin_impl(q->a[0], q->a[1], q->a[2], q->a[3], (int)q->a[4], q->a[5], q->a[6], q->a[7], q->a[8]); break;
            case CQ_END: gpu_scene_end_impl(); break;
            case CQ_DEPTH: gpu_scene_depth_impl(q->a[0]); break;
            case CQ_PRESENT: gpu_present_impl(q->a[0], q->a[1], q->a[2], q->a[3]); __atomic_add_fetch(&g_cq_pres_hecho, 1, __ATOMIC_RELEASE); break;
            case CQ_WANTRAW: gpu_target_want_raw16(); break;
            }
        }"""))
    # d) funciones públicas asíncronas
    v_pub = """void gpu_scene_depth(uint32_t a) { cq_vacia(); gpu_scene_depth_impl(a); }
void gpu_scene_begin(uint32_t color_addr, uint32_t width, uint32_t height, uint32_t stride, int load_ds, uint32_t gxm_format,
                     uint32_t surf_type, uint32_t rw, uint32_t rh) {
    cq_vacia(); gpu_scene_begin_impl(color_addr, width, height, stride, load_ds, gxm_format, surf_type, rw, rh);
}
void gpu_scene_end(void) { cq_vacia(); gpu_scene_end_impl(); }"""
    n_pub = """/* Copia del estado de la superficie actual para el hilo de dibujo (el hilo GPU puede ir por detrás). */
static int g_pb_async = -1;
static int pb_async_activo(void) {
    if (g_pb_async < 0) { const char *e = getenv("PB_GPU_ASINCRONO"); g_pb_async = !(e && *e == '0'); }   /* activado (el bloqueo era gpu_module con g_cs: parche 28) */
    return g_pb_async && g_cq_on > 0 && !g_pb_soy_gpu;
}
typedef struct { uint32_t addr; uint8_t want, raw; } PbSup;
static PbSup g_pb_sup[64]; static int g_pb_nsup;
static PbSup *g_pb_cur; static uint32_t g_pb_cur_addr; static int g_pb_cur_tf = -1, g_pb_en_escena;
static void cq_simple(int tipo, const uint32_t *a, int n) {
    CqSimple *q = (CqSimple *)cq_reserva(sizeof(CqSimple));
    q->tipo = (uint32_t)tipo; q->bytes = (uint32_t)CQ_AL(sizeof(CqSimple));
    for (int i = 0; i < 9; i++) q->a[i] = i < n ? a[i] : 0;
    cq_publica((uint8_t *)q, CQ_AL(sizeof(CqSimple)));
}
void gpu_scene_depth(uint32_t a) {
    if (cq_activo() && pb_async_activo()) { cq_simple(CQ_DEPTH, &a, 1); return; }
    cq_vacia(); gpu_scene_depth_impl(a);
}
void gpu_scene_begin(uint32_t color_addr, uint32_t width, uint32_t height, uint32_t stride, int load_ds, uint32_t gxm_format,
                     uint32_t surf_type, uint32_t rw, uint32_t rh) {
    if (!(cq_activo() && pb_async_activo())) {
        cq_vacia(); gpu_scene_begin_impl(color_addr, width, height, stride, load_ds, gxm_format, surf_type, rw, rh);
        return;
    }
    if (g_vc_lleno) {   /* caché de vértices llena: vaciar con todo parado */
        cq_vacia();
        EnterCriticalSection(&g_cs); vc_inicio_escena(); LeaveCriticalSection(&g_cs);
    }
    int k; for (k = 0; k < g_pb_nsup && g_pb_sup[k].addr != color_addr; k++) {}
    if (k == g_pb_nsup) { if (g_pb_nsup < 64) g_pb_nsup++; else k = 63; g_pb_sup[k].addr = color_addr; g_pb_sup[k].want = g_pb_sup[k].raw = 0; }
    g_pb_cur = &g_pb_sup[k]; g_pb_cur_addr = color_addr; g_pb_cur_tf = tfmt_from_gxm(gxm_format); g_pb_en_escena = 1;
    if (g_pb_cur->want && g_pb_cur_tf == 2) g_pb_cur->raw = 1;
    uint32_t a[9] = { color_addr, width, height, stride, (uint32_t)load_ds, gxm_format, surf_type, rw, rh };
    cq_simple(CQ_BEGIN, a, 9);
}
void gpu_scene_end(void) {
    if (cq_activo() && pb_async_activo()) { g_pb_en_escena = 0; cq_simple(CQ_END, NULL, 0); return; }
    cq_vacia(); gpu_scene_end_impl();
}
/* Consultas del hilo de dibujo durante la escena: de la copia propia si la cola es asíncrona. */
uint32_t pb_target_addr(void) { return g_pb_en_escena ? g_pb_cur_addr : 0; }
int pb_target_raw16(void) { return g_pb_en_escena && g_pb_cur && g_pb_cur->raw; }
int pb_target_f16(void) { return g_pb_en_escena && g_pb_cur_tf == 2; }
void pb_target_want_raw16(void) {
    if (g_pb_en_escena && g_pb_cur && g_pb_cur_tf == 2) g_pb_cur->want = 1;
    cq_simple(CQ_WANTRAW, NULL, 0);
}"""
    reps.append((v_pub, n_pub))
    v_pres = "void gpu_present(uint32_t addr, uint32_t width, uint32_t height, uint32_t stride) { cq_vacia(); gpu_present_impl(addr, width, height, stride); }"
    n_pres = """void gpu_present(uint32_t addr, uint32_t width, uint32_t height, uint32_t stride) {
    if (!(cq_activo() && pb_async_activo())) { cq_vacia(); gpu_present_impl(addr, width, height, stride); return; }
    /* como mucho un fotograma por delante del hilo GPU (retraso de los controles) */
    while (g_cq_pres_enc - __atomic_load_n(&g_cq_pres_hecho, __ATOMIC_ACQUIRE) >= 1) {
        pthread_mutex_lock(&g_cq_mx);
        if (g_cq_head != g_cq_tail) { g_cq_p_espera = 1; g_cq_esperas++; pthread_cond_wait(&g_cq_cp, &g_cq_mx); g_cq_p_espera = 0; }
        pthread_mutex_unlock(&g_cq_mx);
        if (g_cq_head == g_cq_tail) break;
    }
    uint32_t a[4] = { addr, width, height, stride };
    g_cq_pres_enc++;
    cq_simple(CQ_PRESENT, a, 4);
}"""
    reps.append((v_pres, n_pres))
    # e) las consultas públicas usan la copia del hilo de dibujo cuando la cola es asíncrona
    reps.append(("int gpu_target_raw16(void) { return g_cur && g_cur->raw16; }",
                 "int gpu_target_raw16(void) {\n#ifdef __ANDROID__\n    extern int pb_target_raw16(void); if (pb_async_activo() && !pb_en_hilo_gpu()) return pb_target_raw16();\n#endif\n    return g_cur && g_cur->raw16;\n}"))
    reps.append(("int gpu_target_f16(void) { return g_cur && g_cur->tf == 2; }",
                 "int gpu_target_f16(void) {\n#ifdef __ANDROID__\n    extern int pb_target_f16(void); if (pb_async_activo() && !pb_en_hilo_gpu()) return pb_target_f16();\n#endif\n    return g_cur && g_cur->tf == 2;\n}"))
    reps.append(("void gpu_target_want_raw16(void) { if (g_cur && g_cur->tf == 2) g_cur->want_raw16 = 1; }",
                 "void gpu_target_want_raw16(void) {\n#ifdef __ANDROID__\n    extern void pb_target_want_raw16(void); if (pb_async_activo() && !pb_en_hilo_gpu()) { pb_target_want_raw16(); return; }\n#endif\n    if (g_cur && g_cur->tf == 2) g_cur->want_raw16 = 1;\n}"))
    reps.append(("uint32_t gpu_target_addr(void) { return g_cur ? g_cur->addr : 0; }",
                 "uint32_t gpu_target_addr(void) {\n#ifdef __ANDROID__\n    extern uint32_t pb_target_addr(void); if (pb_async_activo() && !pb_en_hilo_gpu()) return pb_target_addr();\n#endif\n    return g_cur ? g_cur->addr : 0;\n}"))
    # f) saber si estamos en el hilo GPU (las consultas internas del hilo GPU usan g_cur)
    reps.append(("""static int g_pre_activo;""", """static int g_pre_activo;
static __thread int g_pb_soy_gpu;
static int pb_en_hilo_gpu(void) { return g_pb_soy_gpu; }"""))
    reps.append(("""    pthread_setname_np(pthread_self(), "GPU Hilo");""", """    pthread_setname_np(pthread_self(), "GPU Hilo");
    g_pb_soy_gpu = 1;"""))
    falta = [v[:60] for v, n in reps if v not in s26]
    if falta:
        print('AVISO: parche 26 no aplicado, faltan:', falta)
    else:
        for v, n in reps: s26 = s26.replace(v, n, 1)
        cambios += 1
        open(f26, 'w', encoding='utf-8').write(s26)

# 27. Resolución interna solo en la imagen principal. Con x2/x3 se agrandaban TODAS las superficies
#     (mapa de sombras 2048x1024 -> 4096x2048, máscara de sombras de jugadores, texturas que pinta el
#     juego...): a x2 la GPU pasaba de 231 a 374 MHz y el teléfono se calentaba mucho. Ahora en Android
#     solo los búferes de pantalla (donde se pinta la escena que se ve) usan la resolución elegida; el
#     resto va a x1. PB_RES_TODAS=1 vuelve a escalarlas todas.
f27 = os.path.join(raiz, 'host', 'gpu_vk.c')
s27 = open(f27, encoding='utf-8').read()
if 'pb_res_para' not in s27:
    reps = [
        ("    uint8_t pb_gpu, pb_cpu;", "    uint8_t pb_gpu, pb_cpu, pb_res;"),
        ("        t->sw = w * g_res; t->sh = h * g_res;",
         "        { uint32_t rf = pb_res_para(addr); t->pb_res = (uint8_t)rf; t->sw = w * rf; t->sh = h * rf; }   /* ANDROID: parches/aplicar.py */"),
        ("                       &t->img, &t->mem, &t->view)) { t->img = VK_NULL_HANDLE; return NULL; }\n        if (g_res > 1) {",
         "                       &t->img, &t->mem, &t->view)) { t->img = VK_NULL_HANDLE; return NULL; }\n        if (t->pb_res > 1) {"),
        ("    VkRect2D sc = { { 0, 0 }, { t->rw * g_res, t->rh * g_res } };",
         "    VkRect2D sc = { { 0, 0 }, { t->rw * t->pb_res, t->rh * t->pb_res } };"),
        ("d->dbias_factor * (float)g_res : d->dbias_factor);",
         "d->dbias_factor * (float)(g_cur ? g_cur->pb_res : g_res) : d->dbias_factor);"),
        ("    const float rs = (float)g_res;", "    const float rs = (float)(g_cur ? g_cur->pb_res : g_res);"),
        ("uint32_t gpu_res_scale(void) { return g_res; }",
         """uint32_t gpu_res_scale(void) { return g_cur && g_cur->pb_res ? g_cur->pb_res : g_res; }
/* ANDROID: resolución de una superficie nueva: la elegida solo en los búferes de pantalla. */
static uint32_t pb_res_para(uint32_t addr) {
    static int todas = -1;
    if (todas < 0) { const char *e = getenv("PB_RES_TODAS"); todas = e && *e == '1'; }
    extern int port_display_is_framebuf(uint32_t addr);
    return (todas || port_display_is_framebuf(addr)) ? g_res : 1u;
}"""),
    ]
    falta = [v[:50] for v, n in reps if v not in s27]
    if falta: print('AVISO: parche 27 no aplicado', falta)
    else:
        for v, n in reps: s27 = s27.replace(v, n, 1)
        cambios += 1
        open(f27, 'w', encoding='utf-8').write(s27)

# 28. gpu_module con su propio candado. gpu_scene_begin toma g_cs y lo suelta gpu_scene_end (la escena
#     entera); con el hilo GPU asíncrono quien empieza la escena es el hilo GPU, y si el hilo de dibujo
#     creaba un shader a mitad de escena (gpu_module -> g_cs) se bloqueaban los dos (el juego no
#     arrancaba). vkCreateShaderModule se puede llamar desde cualquier hilo: basta un candado propio
#     para g_nmods.
f28 = os.path.join(raiz, 'host', 'gpu_vk.c')
s28 = open(f28, encoding='utf-8').read()
v28 = """    EnterCriticalSection(&g_cs);
    int id = 0;
    if (vkCreateShaderModule(g_dev, &smi, NULL, &g_mods[g_nmods]) == VK_SUCCESS) id = (int)g_nmods++;
    LeaveCriticalSection(&g_cs);"""
n28 = """#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (gpu_module con su propio candado) */
    static pthread_mutex_t mx_mods = PTHREAD_MUTEX_INITIALIZER;
    pthread_mutex_lock(&mx_mods);
    int id = 0;
    if (g_nmods < MAX_MODS && vkCreateShaderModule(g_dev, &smi, NULL, &g_mods[g_nmods]) == VK_SUCCESS) id = (int)g_nmods++;
    pthread_mutex_unlock(&mx_mods);
#else
    EnterCriticalSection(&g_cs);
    int id = 0;
    if (vkCreateShaderModule(g_dev, &smi, NULL, &g_mods[g_nmods]) == VK_SUCCESS) id = (int)g_nmods++;
    LeaveCriticalSection(&g_cs);
#endif"""
if v28 in s28 and 'propio candado' not in s28:
    s28 = s28.replace(v28, n28, 1); cambios += 1
    if '#include <pthread.h>' not in s28.split('static int g_pre_activo;')[0]:
        s28 = s28.replace('#include <windows.h>\n', '#include <windows.h>\n#include <pthread.h>\n', 1)
    open(f28, 'w', encoding='utf-8').write(s28)
# 29. Profundidad/stencil sin guardar al acabar la escena (2026-11-09). Todas las pasadas guardaban la
#     profundidad; casi ninguna superficie la vuelve a usar (solo ForceLoad y los mapas de sombras, que
#     se muestrean). Una superficie cuya profundidad nadie ha cargado ni muestreado usa una pasada con
#     storeOp DONT_CARE. PB_DS_GUARDAR=1 vuelve atrás. Ganancia medida pequeña (GPU 76 -> 74 %).
# 30. Filtro anisotrópico 4x en vez de 16x (PB_ANISO=n; 1 = sin). A x2: trabajo de GPU -17 %.
# 31. Pase final: ampliando menos de 1,5x se usa bilineal en vez del bicúbico de 9 lecturas
#     (PB_BICUBICO=1 lo deja). Sin ganancia medible; se deja porque no cambia la imagen a x2.
f29 = os.path.join(raiz, 'host', 'gpu_vk.c')
s29 = open(f29, encoding='utf-8').read()
if 'g_passf_nd' not in s29:
    pares29 = [
    ("static VkRenderPass g_pass_raw, g_pass_raw_load;",
     "static VkRenderPass g_pass_raw, g_pass_raw_load;\nstatic VkRenderPass g_passf_nd[NTFMT], g_pass_raw_nd;   /* ANDROID p29: profundidad/stencil sin guardar al acabar */"),
    ("""    atts[0].format = g_tfmt_vk[0];
    g_pass = g_passf[0];
""", """    atts[0].format = g_tfmt_vk[0];
    g_pass = g_passf[0];
    /* ANDROID p29: la misma pasada sin guardar profundidad/stencil al terminar (en una GPU por
     * mosaicos guardarla cuesta escribir toda la superficie; casi ninguna escena la vuelve a usar). */
    atts[1].storeOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    atts[1].stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    for (int i = 0; i < NTFMT; i++) {
        atts[0].format = g_tfmt_vk[i];
        CHECK(vkCreateRenderPass(g_dev, &rpi, NULL, &g_passf_nd[i]));
    }
    atts[0].format = VK_FORMAT_R16G16B16A16_UINT;
    CHECK(vkCreateRenderPass(g_dev, &rpi, NULL, &g_pass_raw_nd));
    atts[0].format = g_tfmt_vk[0];
    atts[1].storeOp = VK_ATTACHMENT_STORE_OP_STORE;
    atts[1].stencilStoreOp = VK_ATTACHMENT_STORE_OP_STORE;
"""),
    ("""    if (t->raw16) rp.renderPass = (load_ds && t->ds_ready) ? g_pass_raw_load : g_pass_raw;
    else rp.renderPass = (load_ds && t->ds_ready) ? g_passf_load[tf] : g_passf[tf];
    t->ds_ready = 1;
""", """    {   /* ANDROID p29: PB_DS_GUARDAR=1 guarda siempre la profundidad (como antes) */
        static int guardar = -1;
        if (guardar < 0) { const char *e = getenv("PB_DS_GUARDAR"); guardar = e && *e == '1'; }
        if (load_ds) t->pb_ds_uso = 1;
        int nd = !guardar && !t->pb_ds_uso && !t->dtx;        /* nadie la ha cargado ni muestreado nunca */
        int carga = load_ds && t->ds_ready && t->pb_ds_ok;    /* solo se carga si la última escena la guardó */
        if (t->raw16) rp.renderPass = carga ? g_pass_raw_load : nd ? g_pass_raw_nd : g_pass_raw;
        else rp.renderPass = carga ? g_passf_load[tf] : nd ? g_passf_nd[tf] : g_passf[tf];
        t->pb_ds_ok = !nd;
    }
    t->ds_ready = 1;
"""),
    ("uint8_t pb_gpu, pb_cpu, pb_res; ", "uint8_t pb_gpu, pb_cpu, pb_res, pb_ds_uso, pb_ds_ok; "),
    ("""        g_aniso = props.limits.maxSamplerAnisotropy < 16.0f ? props.limits.maxSamplerAnisotropy : 16.0f;
    }""", """        g_aniso = props.limits.maxSamplerAnisotropy < 16.0f ? props.limits.maxSamplerAnisotropy : 16.0f;
#ifdef __ANDROID__   /* p30: filtro anisotrópico moderado en el móvil (16x cuesta mucha GPU). PB_ANISO=n lo cambia; 1 = sin */
        { const char *e = getenv("PB_ANISO"); float a = e ? (float)atof(e) : 4.0f; if (a < 1.0f) a = 1.0f; if (a < g_aniso) g_aniso = a; }
#endif
    }"""),
    ("""    float pc[8] = { 1.0f / sw, 1.0f / sh, sw, sh, g_pp_fxaa, g_pp_sharp, (float)g_pp_out.w / sw, 0 };""",
     """    float pc[8] = { 1.0f / sw, 1.0f / sh, sw, sh, g_pp_fxaa, g_pp_sharp, (float)g_pp_out.w / sw, 0 };
#ifdef __ANDROID__   /* p31: ampliando menos de 1,5x (resolución x2) el bicúbico de 9 lecturas no se nota: bilineal. PB_BICUBICO=1 lo deja */
    { static int bic = -1; if (bic < 0) { const char *e = getenv("PB_BICUBICO"); bic = e && *e == '1'; }
      if (!bic && pc[6] > 1.0f && pc[6] < 1.5f) pc[6] = 1.0f; }
#endif"""),
    ]
    if all(a in s29 for a, b in pares29):
        for a, b in pares29: s29 = s29.replace(a, b, 1)
        cambios += 1
        open(f29, 'w', encoding='utf-8').write(s29)
    else:
        print('AVISO: parches 29-31 no aplicados (el fuente ha cambiado)')
# 32. Palancas analógicas del mando en pantalla (2026-11-10): MandoEnPantalla.java manda la posición
#     exacta (nativoStick, stubs_android.c) y input.c la usa en vez de las teclas mientras se toca.
f32 = os.path.join(raiz, 'host', 'input.c')
s32 = open(f32, encoding='utf-8').read()
v32 = '    rx = keys_axis(k, 6, 7, rx); ry = keys_axis(k, 4, 5, ry);\n'
n32 = '    rx = keys_axis(k, 6, 7, rx); ry = keys_axis(k, 4, 5, ry);\n#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (palancas analógicas del mando en pantalla) */\n    { extern volatile int pb_tactil_eje[4];\n      int ex = pb_tactil_eje[0], ey = pb_tactil_eje[1]; if (ex >= 0 && ey >= 0) { lx = (uint8_t)ex; ly = (uint8_t)ey; }\n      ex = pb_tactil_eje[2]; ey = pb_tactil_eje[3];     if (ex >= 0 && ey >= 0) { rx = (uint8_t)ex; ry = (uint8_t)ey; } }\n#endif\n'
if v32 in s32 and 'pb_tactil_eje' not in s32:
    open(f32, 'w', encoding='utf-8').write(s32.replace(v32, n32, 1)); cambios += 1
# 33. Ampliar sin estirar y toque bien medido (2026-11-10). [video] zoom (100-125 %, PB_ZOOM): la imagen
#     crece igual a lo ancho y a lo alto y se recorta lo que no cabe. Además el toque se traduce sobre el
#     rectángulo real de la imagen (antes sobre toda la pantalla: desviado por las franjas laterales).
pares33g = [('    uint32_t ww = g_swap_ext.width, wh = g_swap_ext.height, dw = ww, dh = ww * h / w;\n    if (dh > wh) { dh = wh; dw = wh * w / h; }\n    int32_t ox = (int32_t)(ww - dw) / 2, oy = (int32_t)(wh - dh) / 2;\n', '    uint32_t ww = g_swap_ext.width, wh = g_swap_ext.height, dw = ww, dh = ww * h / w;\n    if (dh > wh) { dh = wh; dw = wh * w / h; }\n#ifdef __ANDROID__   /* ANDROID p33: ampliar sin estirar ([video] zoom, 100-125 %): la imagen crece igual a lo ancho y a lo\n                      * alto y lo que no cabe se recorta por arriba y por abajo (menos franja negra a los lados) */\n    { static int zoom = -1;\n      if (zoom < 0) { extern int launcher_ini_int(const char *, const char *, int); const char *e = getenv("PB_ZOOM");\n                      zoom = e ? atoi(e) : launcher_ini_int("video", "zoom", 100); if (zoom < 100) zoom = 100; if (zoom > 125) zoom = 125; }\n      dw = dw * (uint32_t)zoom / 100u; dh = dh * (uint32_t)zoom / 100u; }\n#endif\n    uint32_t vw = dw < ww ? dw : ww, vh = dh < wh ? dh : wh;         /* parte de la imagen que cabe en la ventana */\n    int32_t rx = (int32_t)(dw - vw) / 2, ry = (int32_t)(dh - vh) / 2;   /* recorte (en píxeles de destino) */\n    int32_t ox = (int32_t)(ww - vw) / 2, oy = (int32_t)(wh - vh) / 2;\n    g_pres_rect[0] = ox - rx; g_pres_rect[1] = oy - ry; g_pres_rect[2] = (int32_t)dw; g_pres_rect[3] = (int32_t)dh;\n'), ('    bl.srcOffsets[1].x = (int32_t)(post ? dw : pw); bl.srcOffsets[1].y = (int32_t)(post ? dh : ph); bl.srcOffsets[1].z = 1;\n    bl.dstOffsets[0].x = ox; bl.dstOffsets[0].y = oy;\n    bl.dstOffsets[1].x = ox + (int32_t)dw; bl.dstOffsets[1].y = oy + (int32_t)dh; bl.dstOffsets[1].z = 1;\n', '    if (post) {\n        bl.srcOffsets[0].x = rx; bl.srcOffsets[0].y = ry;\n        bl.srcOffsets[1].x = rx + (int32_t)vw; bl.srcOffsets[1].y = ry + (int32_t)vh;\n    } else {   /* sin pase final el origen va a su tamaño: el mismo recorte en sus píxeles */\n        bl.srcOffsets[0].x = (int32_t)((uint64_t)rx * pw / dw); bl.srcOffsets[0].y = (int32_t)((uint64_t)ry * ph / dh);\n        bl.srcOffsets[1].x = (int32_t)((uint64_t)(rx + (int32_t)vw) * pw / dw); bl.srcOffsets[1].y = (int32_t)((uint64_t)(ry + (int32_t)vh) * ph / dh);\n    }\n    bl.srcOffsets[1].z = 1;\n    bl.dstOffsets[0].x = ox; bl.dstOffsets[0].y = oy;\n    bl.dstOffsets[1].x = ox + (int32_t)vw; bl.dstOffsets[1].y = oy + (int32_t)vh; bl.dstOffsets[1].z = 1;\n'), ('static VkRenderPass g_pass_raw, g_pass_raw_load;\n', 'static VkRenderPass g_pass_raw, g_pass_raw_load;\n/* p33: dónde queda la imagen del juego dentro de la ventana (x, y, ancho, alto; puede salirse si hay zoom) */\nstatic volatile int32_t g_pres_rect[4];\nint gpu_ventana_a_panel(int mx, int my, int *px, int *py) {   /* punto de la ventana -> panel táctil de la Vita (1920x1088) */\n    int32_t x0 = g_pres_rect[0], y0 = g_pres_rect[1], w = g_pres_rect[2], h = g_pres_rect[3];\n    if (w <= 0 || h <= 0) return 0;\n    int x = (int)((int64_t)(mx - x0) * 1920 / w), y = (int)((int64_t)(my - y0) * 1088 / h);\n    *px = x < 0 ? 0 : x > 1919 ? 1919 : x; *py = y < 0 ? 0 : y > 1087 ? 1087 : y;\n    return 1;\n}\n')]
pares33i = [('        g_mouse_x = mx * 1920 / ww;\n        g_mouse_y = my * 1088 / wh;\n', '        g_mouse_x = mx * 1920 / ww;\n        g_mouse_y = my * 1088 / wh;\n#ifdef __ANDROID__   /* ANDROID p33: el toque se mide sobre la imagen del juego, no sobre toda la pantalla (franjas, zoom) */\n        { extern int gpu_ventana_a_panel(int mx, int my, int *px, int *py); int tx, ty;\n          if (gpu_ventana_a_panel(mx, my, &tx, &ty)) { g_mouse_x = tx; g_mouse_y = ty; } }\n#endif\n')]
for f33, pares33, marca33 in ((os.path.join(raiz, 'host', 'gpu_vk.c'), pares33g, 'g_pres_rect'), (os.path.join(raiz, 'host', 'input.c'), pares33i, 'gpu_ventana_a_panel')):
    s33 = open(f33, encoding='utf-8').read()
    if marca33 not in s33 and all(a33 in s33 for a33, b33 in pares33):
        for a33, b33 in pares33: s33 = s33.replace(a33, b33, 1)
        open(f33, 'w', encoding='utf-8').write(s33); cambios += 1
    elif marca33 not in s33: print('AVISO: parche 33 no aplicado en', f33)
# 34. Traza de palancas (PB_PALANCA_TRAZA=1): cada cambio de las palancas que ve el juego, en log.txt.
f34 = os.path.join(raiz, 'host', 'input.c')
s34 = open(f34, encoding='utf-8').read()
v34 = '      ex = pb_tactil_eje[2]; ey = pb_tactil_eje[3];     if (ex >= 0 && ey >= 0) { rx = (uint8_t)ex; ry = (uint8_t)ey; } }\n#endif\n'
n34 = '      ex = pb_tactil_eje[2]; ey = pb_tactil_eje[3];     if (ex >= 0 && ey >= 0) { rx = (uint8_t)ex; ry = (uint8_t)ey; }\n      /* PB_PALANCA_TRAZA=1: escribe cada cambio de las palancas que ve el juego (p34) */\n      static int tr = -1; static uint32_t ult; if (tr < 0) tr = getenv("PB_PALANCA_TRAZA") ? 1 : 0;\n      uint32_t ahora = (uint32_t)lx | ((uint32_t)ly << 8) | ((uint32_t)rx << 16) | ((uint32_t)ry << 24);\n      if (tr && ahora != ult) { printf("[palanca] izq %u,%u der %u,%u (tactil %d)\\n", lx, ly, rx, ry, pb_tactil_eje[0]); fflush(stdout); ult = ahora; } }\n#endif\n'
if v34 in s34 and 'PB_PALANCA_TRAZA' not in s34:
    open(f34, 'w', encoding='utf-8').write(s34.replace(v34, n34, 1)); cambios += 1
# 35. Cubemaps de luz negros (2026-11-13): el parche 19 devuelve la textura del fotograma anterior sin pasar
#     por pend_overlap, que era quien marcaba la superficie como «la lee la CPU» (pb_cpu). La superficie de
#     los cubemaps (64x512) quedaba entonces como «solo GPU» (parche 20) y no volvía a la memoria del juego:
#     la luz ambiente de jugadores y estadio era 0 y todo lo que no da el sol salía negro (caras en RTTS,
#     estadio de lejos en los cambios de entrada). Ahora ese camino también marca pb_cpu.
f35 = os.path.join(raiz, 'host', 'gpu_vk.c')
s35 = open(f35, encoding='utf-8').read()
v35 = 'if (g && !g->resident && a < g->addr + g->gstride * g->h * g_tfmt_bpp[g->tf] && g->addr < a + n) { x->scene = g_stat_scenes; return x; }'
n35 = 'if (g && !g->resident && a < g->addr + g->gstride * g->h * g_tfmt_bpp[g->tf] && g->addr < a + n) { g->pb_cpu = 1; x->scene = g_stat_scenes; return x; }   /* p35: la lee la CPU */'
if v35 in s35:
    open(f35, 'w', encoding='utf-8').write(s35.replace(v35, n35, 1)); cambios += 1
elif n35 not in s35: print('AVISO: parche 35 no aplicado')
# 36. «Solo GPU» únicamente para superficies que se redibujan en cada fotograma (2026-11-13). El parche 20
#     dejaba de copiar a la memoria del juego cualquier superficie servida como textura desde la GPU. Pero
#     hay superficies que se componen pocas veces y luego el juego lee de su memoria por otro camino: la cara
#     del jugador creado (RTTS) salía negra. Ahora hace falta además que la superficie se haya dibujado en
#     60 fotogramas seguidos (sombras de jugadores, etc.); las que se dibujan de vez en cuando vuelven a la
#     memoria como en el PC.
f36 = os.path.join(raiz, 'host', 'gpu_vk.c')
s36 = open(f36, encoding='utf-8').read()
if 'pb_fot_seguidos' not in s36:
    a1 = '} Target;\n'
    b1 = """#ifdef __ANDROID__
    uint32_t pb_ufr; uint16_t pb_nfr;                         /* ANDROID p36: último fotograma dibujado / fotogramas seguidos */
#endif
} Target;
#ifdef __ANDROID__
/* ANDROID p36: true si la superficie lleva 60 fotogramas seguidos dibujándose (se llama al acabar sus escenas) */
static int pb_fot_seguidos(Target *t) {
    extern unsigned port_display_frames(void);
    unsigned f = port_display_frames();
    if (f != t->pb_ufr) { t->pb_nfr = (f == t->pb_ufr + 1u) ? (uint16_t)(t->pb_nfr < 60000 ? t->pb_nfr + 1 : t->pb_nfr) : 0; t->pb_ufr = f; }
    return t->pb_nfr >= 60;
}
#endif
"""
    a2 = '(t)->w * (t)->h >= 16384u && !getenv("PB_FB_MEMORIA")'
    b2 = '(t)->w * (t)->h >= 16384u && pb_fot_seguidos(t) && !getenv("PB_FB_MEMORIA")'
    if s36.count(a1) == 1 and a2 in s36:
        s36 = s36.replace(a1, b1, 1).replace(a2, b2, 1)
        open(f36, 'w', encoding='utf-8').write(s36); cambios += 1
    else: print('AVISO: parche 36 no aplicado')
# 37. Volver desde otra app (2026-11-13): al pasar a segundo plano Android destruye la ventana y el juego
#     seguía presentando en la superficie vieja («BufferQueue has been abandoned»): se oía pero la pantalla
#     quedaba negra. Ahora en segundo plano no se presenta y al volver (o si la superficie se pierde) se
#     crean una superficie y una swapchain nuevas; si la ventana nueva aún no está lista se reintenta cada
#     250 ms. arranque_android.c avisa con gpu_android_ciclo().
f37 = os.path.join(raiz, 'host', 'gpu_vk.c')
s37 = open(f37, encoding='utf-8').read()
if 'gpu_android_ciclo' not in s37:
    a1 = 'int gpu_has_window(void) { return g_ok && g_win != NULL; }\n'
    b1 = a1 + """#ifdef __ANDROID__   /* ANDROID p37: superficie nueva al volver desde otra app */
static volatile int g_pb_fondo;          /* 0 normal, 1 en segundo plano, 2 hay que crear superficie nueva */
static volatile uint32_t g_pb_fondo_t;   /* SDL_GetTicks del aviso / del último intento */
void gpu_android_ciclo(int estado) { g_pb_fondo_t = SDL_GetTicks(); g_pb_fondo = estado; }
static int pb_superficie_nueva(void) {
    uint32_t ahora = SDL_GetTicks();
    if (ahora - g_pb_fondo_t < 250u) return 0;        /* da tiempo a que Android entregue la ventana nueva */
    g_pb_fondo_t = ahora;
    vkDeviceWaitIdle(g_dev);
    if (g_swap) { vkDestroySwapchainKHR(g_dev, g_swap, NULL); g_swap = VK_NULL_HANDLE; }
    if (g_surface) { vkDestroySurfaceKHR(g_inst, g_surface, NULL); g_surface = VK_NULL_HANDLE; }
    if (!SDL_Vulkan_CreateSurface(g_win, g_inst, &g_surface)) {
        printf("[gpu] superficie nueva: SDL_Vulkan_CreateSurface falló (%s), se reintenta\\n", SDL_GetError()); fflush(stdout);
        g_surface = VK_NULL_HANDLE; return 0;
    }
    int ok = swapchain_create();
    printf("[gpu] superficie nueva al volver a la app: %s\\n", ok ? "lista" : "falló, se reintenta"); fflush(stdout);
    if (ok) g_pb_fondo = 0;
    return ok;
}
#endif
"""
    a2 = '    pump_events();\n    if (!g_swap && !swapchain_create()) { LeaveCriticalSection(&g_cs); return; }\n'
    b2 = """    pump_events();
#ifdef __ANDROID__   /* ANDROID p37: en segundo plano no se presenta; al volver, superficie nueva */
    if (g_pb_fondo == 1) { LeaveCriticalSection(&g_cs); return; }
    if (g_pb_fondo == 2 && !pb_superficie_nueva()) { LeaveCriticalSection(&g_cs); return; }
    if (!g_surface) { LeaveCriticalSection(&g_cs); return; }
#endif
    if (!g_swap && !swapchain_create()) { LeaveCriticalSection(&g_cs); return; }
"""
    a3 = '    VkResult r = vkAcquireNextImageKHR(g_dev, g_swap, UINT64_MAX, g_sem_acq, VK_NULL_HANDLE, &idx);\n'
    b3 = a3 + """#ifdef __ANDROID__   /* ANDROID p37: superficie perdida (ventana destruida): se crea otra */
    if (r != VK_SUCCESS && r != VK_SUBOPTIMAL_KHR && r != VK_TIMEOUT && r != VK_NOT_READY) {
        static uint32_t nerr; if (nerr++ % 60 == 0) { printf("[gpu] adquirir imagen: %d, superficie nueva\\n", (int)r); fflush(stdout); }
        if (g_pb_fondo != 1) { g_pb_fondo_t = SDL_GetTicks(); g_pb_fondo = 2; }
        LeaveCriticalSection(&g_cs); return;
    }
#endif
"""
    if all(a in s37 for a in (a1, a2, a3)):
        s37 = s37.replace(a1, b1, 1).replace(a2, b2, 1).replace(a3, b3, 1)
        open(f37, 'w', encoding='utf-8').write(s37); cambios += 1
    else: print('AVISO: parche 37 no aplicado', [a[:40] for a in (a1, a2, a3) if a not in s37])
s37 = open(f37, encoding='utf-8').read()
a0 = 'X(vkGetPhysicalDeviceSurfaceFormatsKHR) X(vkGetPhysicalDeviceSurfacePresentModesKHR)\n'
if 'X(vkDestroySurfaceKHR)' not in s37 and a0 in s37:   # p37: vkDestroySurfaceKHR se carga como las demás
    open(f37, 'w', encoding='utf-8').write(s37.replace(a0, a0[:-1] + ' X(vkDestroySurfaceKHR)\n', 1)); cambios += 1
# 38. Videomarcador del estadio a la resolución elegida (2026-11-13). Con el parche 27 el videomarcador (ficha del
#     jugador) salía muy borroso a x2. Buscado por descarte con PB_RES_TAMANOS y capturas: es la superficie que el
#     juego declara de 16x16 (pinta más grande de lo que declara). Las superficies con los tamaños de PB_RES_TAMANOS
#     (por defecto "16x16") siguen la resolución elegida; PB_TRAZA_SUP=1 lista cada superficie creada.
f38 = os.path.join(raiz, 'host', 'gpu_vk.c')
s38 = open(f38, encoding='utf-8').read()
if 'pb_res_tamano' not in s38:
    a1 = '{ uint32_t rf = pb_res_para(addr); t->pb_res'
    b1 = '{ uint32_t rf = pb_res_tamano(w, h) ? g_res : pb_res_para(addr); if (getenv("PB_TRAZA_SUP")) { printf("[sup] 0x%08X %ux%u tf %d res %u\\n", addr, w, h, tf, rf); fflush(stdout); } t->pb_res'
    a2 = 'static uint32_t pb_res_para(uint32_t addr) {'
    b2 = """/* ANDROID p38: superficies que siguen la resolución elegida aunque no sean pantalla (videomarcador) */
static int pb_res_tamano(uint32_t w, uint32_t h) {
    static uint32_t tw[8], th[8]; static int n = -1;
    if (n < 0) {
        const char *e = getenv("PB_RES_TAMANOS"); if (!e) e = "16x16";
        n = 0;
        while (*e && n < 8) { unsigned a = 0, b = 0; if (sscanf(e, "%ux%u", &a, &b) == 2) { tw[n] = a; th[n] = b; n++; }
                              e = strchr(e, ','); if (!e) break; e++; }
    }
    for (int i = 0; i < n; i++) if (tw[i] == w && th[i] == h) return 1;
    return 0;
}
""" + a2
    if a1 in s38 and a2 in s38:
        s38 = s38.replace(a1, b1, 1).replace(a2, b2, 1)
        open(f38, 'w', encoding='utf-8').write(s38); cambios += 1
    else: print('AVISO: parche 38 no aplicado')
# 39. Resolución x1,5 (2026-11-13): la escala de cada superficie se guarda en mitades (pb_res2: 2 = x1, 3 = x1,5,
#     4 = x2) y se usa como decimal en el viewport, el recorte, el sesgo de profundidad y res_multiplier de los
#     shaders. [video] media=1 (o PB_RES15=1) pide x1,5; la pantalla de opciones lo ofrece entre x1 y x2.
f39 = os.path.join(raiz, 'host', 'gpu_vk.c')
s39 = open(f39, encoding='utf-8').read()
if 'g_res2' not in s39:
    pares39 = [
        ('static uint32_t g_res = 1;\n', 'static uint32_t g_res = 1;\nstatic uint32_t g_res2 = 2;   /* ANDROID p39: escala de la pantalla en mitades (3 = x1,5) */\n'),
        ('uint8_t pb_gpu, pb_cpu, pb_res, pb_ds_uso, pb_ds_ok;', 'uint8_t pb_gpu, pb_cpu, pb_res, pb_ds_uso, pb_ds_ok, pb_res2;'),
        ('t->pb_res = (uint8_t)rf; t->sw = w * rf; t->sh = h * rf; }',
         '{ uint32_t r2 = rf > 1 ? g_res2 : 2u; t->pb_res2 = (uint8_t)r2; t->pb_res = (uint8_t)((r2 + 1) / 2); t->sw = (w * r2 + 1) / 2; t->sh = (h * r2 + 1) / 2; } }'),
        ('        if (t->pb_res > 1) {\n            if (!image_new_fmt(w, h,', '        if (t->pb_res2 > 2) {\n            if (!image_new_fmt(w, h,'),
        ('(float)(g_cur ? g_cur->pb_res : g_res) : d->dbias_factor);', '(g_cur ? g_cur->pb_res2 * 0.5f : g_res2 * 0.5f) : d->dbias_factor);'),
        ('{ t->rw * t->pb_res, t->rh * t->pb_res }', '{ (t->rw * t->pb_res2 + 1) / 2, (t->rh * t->pb_res2 + 1) / 2 }'),
        ('const float rs = (float)(g_cur ? g_cur->pb_res : g_res);', 'const float rs = g_cur ? g_cur->pb_res2 * 0.5f : g_res2 * 0.5f;'),
        ('uint32_t gpu_res_scale(void) { return g_cur && g_cur->pb_res ? g_cur->pb_res : g_res; }\n',
         'uint32_t gpu_res_scale(void) { return g_cur && g_cur->pb_res ? g_cur->pb_res : g_res; }\n'
         'float gpu_res_scalef(void) { return g_cur && g_cur->pb_res2 ? g_cur->pb_res2 * 0.5f : g_res2 * 0.5f; }   /* ANDROID p39 */\n'),
        ('        g_res = r < 1 ? 1u : r > 4 ? 4u : (uint32_t)r;\n',
         '        g_res = r < 1 ? 1u : r > 4 ? 4u : (uint32_t)r;\n'
         '        g_res2 = g_res * 2u;   /* ANDROID p39: x1,5 con [video] media=1 o PB_RES15=1 */\n'
         '        { const char *m = getenv("PB_RES15"); int med = m ? atoi(m) : launcher_ini_int("video", "media", 0);\n'
         '          if (med && g_res <= 2) { g_res = 2u; g_res2 = 3u; printf("[gpu] resolución interna x1,5\\n"); } }\n'),
    ]
    falta = [a[:50] for a, b in pares39 if a not in s39]
    if falta: print('AVISO: parche 39 no aplicado', falta)
    else:
        for a, b in pares39: s39 = s39.replace(a, b, 1)
        open(f39, 'w', encoding='utf-8').write(s39); cambios += 1
for f39b, a39b, b39b in ((os.path.join(raiz, 'host', 'gxm.c'), '(float)gpu_res_scale() };', 'gpu_res_scalef() };   /* ANDROID p39 */'),
                         (os.path.join(raiz, 'host', 'gpu.h'), 'uint32_t gpu_res_scale(void);', 'uint32_t gpu_res_scale(void);\nfloat gpu_res_scalef(void);   /* ANDROID p39: escala decimal (x1,5) */')):
    s39b = open(f39b, encoding='utf-8').read()
    if 'gpu_res_scalef' not in s39b:
        if a39b in s39b: open(f39b, 'w', encoding='utf-8').write(s39b.replace(a39b, b39b, 1)); cambios += 1
        else: print('AVISO: parche 39 no aplicado en', f39b)
# 39b. El log y arranque.txt dicen x1,5 (antes salía «x1,5» y luego «x2», el entero de apoyo).
s39c = open(f39, encoding='utf-8').read()
a39c = ('printf("[gpu] resolución interna x1,5\\n"); } }\n        printf("[gpu] resolución interna x%u\\n", g_res);\n'
        '        { extern void arranque(const char *fmt, ...); arranque("gpu: tarjeta elegida %s; resolución interna x%u", props.deviceName, g_res); }\n')
b39c = (' } }\n        { const char *rt = g_res2 == 3u ? "1,5" : g_res == 1 ? "1" : g_res == 2 ? "2" : g_res == 3 ? "3" : "4";   /* ANDROID p39b */\n'
        '          printf("[gpu] resolución interna x%s\\n", rt);\n'
        '          { extern void arranque(const char *fmt, ...); arranque("gpu: tarjeta elegida %s; resolución interna x%s", props.deviceName, rt); } }\n')
if 'p39b' not in s39c:
    if a39c in s39c: open(f39, 'w', encoding='utf-8').write(s39c.replace(a39c, b39c, 1)); cambios += 1
    else: print('AVISO: parche 39b no aplicado')
# 40. Resumen de escenas por tiempo (pruebas): PB_RESUMEN=t<segundos> resume el primer fotograma tras esos segundos
#     desde la primera escena (para cazar una toma concreta sin saber su número de fotograma).
f40 = os.path.join(raiz, 'host', 'gxm.c')
s40 = open(f40, encoding='utf-8').read()
a40 = 'pb_res_on = e ? 1 : 0; pb_res_fot = e ? atol(e) : 0; }'
b40 = ('pb_res_on = e ? 1 : 0; pb_res_fot = e ? atol(e) : 0;\n'
       '        if (e && *e == \'t\') { pb_res_seg = atol(e + 1); pb_res_fot = 0x7FFFFFFF; struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); pb_res_t0 = ts.tv_sec; } }   /* ANDROID p40 */\n'
       '    if (pb_res_seg && pb_res_activo == 2 && pb_res_rep < 12) { pb_res_activo = 0; pb_res_seg += 2; pb_res_rep++; pb_res_fot = 0x7FFFFFFF; }\n'
       '    if (pb_res_seg && !pb_res_activo) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); if (ts.tv_sec - pb_res_t0 >= pb_res_seg) pb_res_fot = 0; }')
a40b = 'static int pb_res_on = -1, pb_res_activo;'
b40b = '#include <time.h>\nstatic long pb_res_seg, pb_res_t0; static int pb_res_rep;   /* ANDROID p40 */\nstatic int pb_res_on = -1, pb_res_activo;'
if 'p40' not in s40:
    if a40 in s40 and a40b in s40: open(f40, 'w', encoding='utf-8').write(s40.replace(a40, b40, 1).replace(a40b, b40b, 1)); cambios += 1
    else: print('AVISO: parche 40 no aplicado')
# 41. Traza de funciones de la GPU (depthClamp, etc.) en el log.
s41 = open(f40.replace('gxm.c', 'gpu_vk.c'), encoding='utf-8').read()
a41 = '    if (have.depthClamp && !env_cached("MLB15_SIN_DEPTHCLAMP")) { want.depthClamp = VK_TRUE; g_depth_clamp = VK_TRUE; }\n'
b41 = a41 + ('    printf("[gpu] funciones: depthClamp %d depthBiasClamp %d fillModeNonSolid %d shaderClipDistance %d   /* ANDROID p41 */\\n",\n'
             '           (int)have.depthClamp, (int)have.depthBiasClamp, (int)have.fillModeNonSolid, (int)have.shaderClipDistance);\n')
if 'p41' not in s41:
    if a41 in s41: open(f40.replace('gxm.c', 'gpu_vk.c'), 'w', encoding='utf-8').write(s41.replace(a41, b41, 1)); cambios += 1
    else: print('AVISO: parche 41 no aplicado')
# 42. Estadio y cielo negros en las tomas lejanas (2026-11-13). Con los búferes del parche 8 (vértices 16 MB por escena)
#     la presentación con los dos equipos formados en las líneas llenaba el de vértices («escena llena 51179», máx.
#     16383 KB) y se descartaba todo lo que venía después en la escena: gradas, estadio y cielo. Vuelven a 32 MB
#     (como en el PC) y los índices a 6 MB (se midieron 2,7 MB con el límite en 3).
f42 = os.path.join(raiz, 'host', 'gpu_vk.c')
s42 = open(f42, encoding='utf-8').read()
a42 = '#define VB_SIZE   (16u << 20)   /* ANDROID: parches/aplicar.py */'
b42 = '#define VB_SIZE   (32u << 20)   /* ANDROID: parches/aplicar.py (p42: 16 MB se llenaba en las tomas lejanas) */'
a42b = '#ifdef __ANDROID__\n#define IB_SIZE   (3u << 20)\n'
b42b = '#ifdef __ANDROID__\n#define IB_SIZE   (6u << 20)   /* p42 */\n'
if 'p42' not in s42:
    if a42 in s42 and a42b in s42: open(f42, 'w', encoding='utf-8').write(s42.replace(a42, b42, 1).replace(a42b, b42b, 1)); cambios += 1
    else: print('AVISO: parche 42 no aplicado')
# 43. Público «de cartón» (2026-11-13): [android] publico=2 (o PB_PUBLICO=2). Se dibujan las figuras planas de las
#     gradas, pero el atlas del que salen (~40 espectadores 3D con esqueleto, ~70 000 índices) solo se vuelve a
#     dibujar cada PB_PUBLICO_CADA fotogramas (10 por defecto: 3 veces por segundo); entre medias se reutiliza.
#     publico=0 sin público (por defecto), 1 completo, 2 cartón.
f43 = os.path.join(raiz, 'host', 'gxm.c')
s43 = open(f43, encoding='utf-8').read()
a43 = r'''    static int on = -1;
    static uint32_t atlas[8]; static int natlas;
    static struct { uint32_t gxp; int8_t es; } cache[512];
    if (on < 0) {
        extern int launcher_ini_int(const char *section, const char *key, int def);
        const char *e = getenv("PB_PUBLICO");
        on = e && *e ? (*e == '0') : !launcher_ini_int("android", "publico", 0);   /* por defecto sin público */
        if (on) printf("[publico] sin público (android publico=0)\n");
    }
    if (!on) return 0;
    uint32_t t = gpu_target_addr();
    for (int i = 0; i < natlas; i++) if (atlas[i] == t) return 1;   /* escena del atlas del público */'''
b43 = r'''    static int on = -1, cada = 10;   /* ANDROID p43: on = 1 sin público, 2 cartón, 0 completo */
    static uint32_t atlas[8]; static int natlas;
    static struct { uint32_t gxp; int8_t es; } cache[512];
    if (on < 0) {
        extern int launcher_ini_int(const char *section, const char *key, int def);
        const char *e = getenv("PB_PUBLICO");
        int v = e && *e ? atoi(e) : launcher_ini_int("android", "publico", 0);   /* por defecto sin público */
        on = v == 2 ? 2 : v == 0 ? 1 : 0;
        const char *ec = getenv("PB_PUBLICO_CADA"); if (ec) cada = atoi(ec); if (cada < 1) cada = 1;
        if (on == 1) printf("[publico] sin público (android publico=0)\n");
        if (on == 2) printf("[publico] de cartón: el atlas se dibuja cada %d fotogramas\n", cada);
    }
    if (!on) return 0;
    uint32_t t = gpu_target_addr();
    for (int i = 0; i < natlas; i++) if (atlas[i] == t) {   /* escena del atlas del público */
        if (on == 1) return 1;
        extern unsigned port_display_frames(void);
        static unsigned ult = ~0u, act = ~0u;
        unsigned fr = port_display_frames();
        if (fr != act) { act = fr; if (ult == ~0u || fr - ult >= (unsigned)cada) ult = fr; }
        return fr != ult;
    }'''
a43b = '''        if (k == natlas && natlas < 8 && tx.data) { atlas[natlas++] = tx.data; printf("[publico] atlas en 0x%08X: sus escenas no se dibujan\\n", tx.data); }
    }
    return 1;'''
b43b = '''        if (k == natlas && natlas < 8 && tx.data) { atlas[natlas++] = tx.data; printf("[publico] atlas en 0x%08X\\n", tx.data); }
    }
    return on == 1;'''
if 'p43' not in s43:
    if a43 in s43 and a43b in s43: open(f43, 'w', encoding='utf-8').write(s43.replace(a43, b43, 1).replace(a43b, b43b, 1)); cambios += 1
    else: print('AVISO: parche 43 no aplicado', a43 in s43, a43b in s43)
# 44. Medida (2026-11-14): tiempo en psarc_read (leer y descomprimir del WAD) para cruzarlo con los tirones
#     visibles (línea "[pantalla]" de compat_win.c, que lo imprime cada 5 s).
f44 = os.path.join(raiz, 'host', 'psarc.c')
s44 = open(f44, encoding='utf-8').read()
a44 = 'int64_t psarc_read(int a, int entry, uint64_t off, void *dst, uint64_t len) {\n'
b44 = ('/* ANDROID p44: medida del tiempo de lectura (compat_win.c lo imprime con [pantalla]) */\n'
       '#include <time.h>\n'
       'volatile double pb_psarc_ms, pb_psarc_max; volatile unsigned pb_psarc_n; volatile unsigned long long pb_psarc_bytes;\n'
       'static int64_t psarc_read_real(int a, int entry, uint64_t off, void *dst, uint64_t len);\n'
       'int64_t psarc_read(int a, int entry, uint64_t off, void *dst, uint64_t len) {\n'
       '    struct timespec t0, t1; clock_gettime(CLOCK_MONOTONIC, &t0);\n'
       '    int64_t r = psarc_read_real(a, entry, off, dst, len);\n'
       '    clock_gettime(CLOCK_MONOTONIC, &t1);\n'
       '    double ms = (t1.tv_sec - t0.tv_sec) * 1e3 + (t1.tv_nsec - t0.tv_nsec) / 1e6;\n'
       '    pb_psarc_ms += ms; pb_psarc_n++; if (r > 0) pb_psarc_bytes += (unsigned long long)r; if (ms > pb_psarc_max) pb_psarc_max = ms;\n'
       '    return r;\n'
       '}\n'
       'static int64_t psarc_read_real(int a, int entry, uint64_t off, void *dst, uint64_t len) {\n')
if 'p44' not in s44:
    if a44 in s44: open(f44, 'w', encoding='utf-8').write(s44.replace(a44, b44, 1)); cambios += 1
    else: print('AVISO: parche 44 no aplicado')
# 45. sceGxmFinish ligero (2026-11-14). El juego llama a sceGxmFinish en ráfagas (10-21 veces cada ~10 s, en
#     cada lanzamiento) desde sub_81032150, que espera a la GPU para liberar recursos (fotos del videomarcador,
#     fuegos, logotipos...). Con el hilo GPU asíncrono y 10 escenas en vuelo eso costaba hasta 40 ms y los
#     tramos con «Finish» eran justo los de tirones visibles (2-3 % de fotogramas dobles). La GPU no lee la
#     memoria del juego (texturas y vértices se copian), así que basta con vaciar la cola del hilo GPU y
#     completar las escenas cuyo resultado vuelve a la memoria del juego; la escena principal (solo GPU) no
#     se espera. PB_FINISH_COMPLETO=1 vuelve a esperar todo.
f45 = os.path.join(raiz, 'host', 'gpu_vk.c')
s45 = open(f45, encoding='utf-8').read()
a45 = 'void gpu_sync_all_m(int motivo) { cq_vacia(); gpu_sync_all_m_impl(motivo); }\n'
b45 = a45 + ('void gpu_finish_ligero(void) {   /* ANDROID p45: sceGxmFinish sin esperar a las escenas que se quedan en la GPU */\n'
             '    { static int sin_cola = -1; if (sin_cola < 0) sin_cola = getenv("PB_FINISH_SIN_COLA") != NULL; if (!sin_cola) cq_vacia(); }\n'
             '    if (!g_ok) return;\n'
             '    EnterCriticalSection(&g_cs);\n'
             '    for (int k = 0; k < g_nctx; k++) {\n'
             '        Target *t = g_ctx[k].busy ? g_ctx[k].tgt : NULL;\n'
             '        if (t && !t->resident && !PB_FB_SOLO_GPU(t)) CTXC(&g_ctx[k], 7);\n'
             '    }\n'
             '    LeaveCriticalSection(&g_cs);\n'
             '}\n')
if 'gpu_finish_ligero' not in s45:
    if a45 in s45: s45 = s45.replace(a45, b45, 1); open(f45, 'w', encoding='utf-8').write(s45); cambios += 1
    else: print('AVISO: parche 45 no aplicado (gpu_vk.c)')
f45b = os.path.join(raiz, 'host', 'gxm.c')
s45b = open(f45b, encoding='utf-8').read()
a45b = '    uint32_t quien = lr;\n    gpu_sync_all_m(7);\n'
b45b = ('    uint32_t quien = lr;\n'
        '    { static int completo = -1; if (completo < 0) completo = getenv("PB_FINISH_COMPLETO") != NULL;   /* ANDROID p45 */\n'
        '      extern void gpu_finish_ligero(void);\n'
        '      if (completo) gpu_sync_all_m(7); else gpu_finish_ligero(); }\n')
if 'gpu_finish_ligero' not in s45b:
    if a45b in s45b: open(f45b, 'w', encoding='utf-8').write(s45b.replace(a45b, b45b, 1)); cambios += 1
    else: print('AVISO: parche 45 no aplicado (gxm.c)')
# 46. Uniformes por escena 3 -> 6 MB (2026-11-14): en la entrada al partido y en algunas jugadas se medían
#     3006 KB con el tope en 3 MB y se descartaban dibujos («escena llena 7160 (vértices 0)»): otra causa del
#     estadio negro, además del búfer de vértices del parche 42.
f46 = os.path.join(raiz, 'host', 'gpu_vk.c')
s46 = open(f46, encoding='utf-8').read()
a46 = '#ifdef __ANDROID__\n#define MB_SIZE   (3u << 20)\n'
b46 = '#ifdef __ANDROID__\n#define MB_SIZE   (6u << 20)   /* p46: 3 MB se llenaba */\n'
if 'p46' not in s46:
    if a46 in s46: open(f46, 'w', encoding='utf-8').write(s46.replace(a46, b46, 1)); cambios += 1
    else: print('AVISO: parche 46 no aplicado')
# 47. Tiempo de GPU por escena (pruebas, 2026-12-05): PB_GPU_TIEMPOS=1 pone timestamps de Vulkan al
#     principio y al final del cmd buffer de cada escena y cada 5 s escribe «[gputiempo]» con los ms de GPU
#     por segundo de cada tipo de superficie (tamaño/formato/res|mem). Para saber qué escena se come la GPU
#     a 60 FPS (la resolución no influía: no es el relleno de píxeles). Apagado no cuesta nada.
f47 = os.path.join(raiz, 'host', 'gpu_vk.c')
s47 = open(f47, encoding='utf-8').read()
if 'pb_ts_inicio' not in s47:
    ok47 = True
    d47 = r'''#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py p47 (PB_GPU_TIEMPOS=1: tiempo de GPU por escena) */
static int pb_ts_on = -1;
static VkQueryPool pb_ts_pool;
static double pb_ts_ns;   /* ns por tic */
static PFN_vkCmdWriteTimestamp pb_ts_wr;
static PFN_vkCmdResetQueryPool pb_ts_rst;
static PFN_vkGetQueryPoolResults pb_ts_get;
static uint8_t pb_ts_ok[NCTX];
static uint16_t pb_ts_w[NCTX], pb_ts_h[NCTX]; static uint8_t pb_ts_tf[NCTX], pb_ts_res[NCTX];
static struct { uint16_t w, h; uint8_t tf, res; unsigned n; double ms; } pb_ts_tab[48];
static double pb_ts_t0;
static int pb_ts_activo(void) {
    if (pb_ts_on >= 0) return pb_ts_on;
    pb_ts_on = getenv("PB_GPU_TIEMPOS") ? 1 : 0;
    if (!pb_ts_on) return 0;
    PFN_vkCreateQueryPool cqp = (PFN_vkCreateQueryPool)vkGetDeviceProcAddr(g_dev, "vkCreateQueryPool");
    pb_ts_wr = (PFN_vkCmdWriteTimestamp)vkGetDeviceProcAddr(g_dev, "vkCmdWriteTimestamp");
    pb_ts_rst = (PFN_vkCmdResetQueryPool)vkGetDeviceProcAddr(g_dev, "vkCmdResetQueryPool");
    pb_ts_get = (PFN_vkGetQueryPoolResults)vkGetDeviceProcAddr(g_dev, "vkGetQueryPoolResults");
    VkPhysicalDeviceProperties pp; vkGetPhysicalDeviceProperties(g_phys, &pp);
    pb_ts_ns = pp.limits.timestampPeriod;
    VkQueryPoolCreateInfo qi = { VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO };
    qi.queryType = VK_QUERY_TYPE_TIMESTAMP; qi.queryCount = 2 * NCTX;
    if (!cqp || !pb_ts_wr || !pb_ts_rst || !pb_ts_get || cqp(g_dev, &qi, NULL, &pb_ts_pool) != VK_SUCCESS) pb_ts_on = 0;
    printf("[gputiempo] %s (%.2f ns por tic)\n", pb_ts_on ? "activado" : "no disponible", pb_ts_ns);
    return pb_ts_on;
}
static void pb_ts_inicio(void) {
    if (!pb_ts_activo()) return;
    pb_ts_rst(g_cmd, pb_ts_pool, 2u * (uint32_t)g_ctx_i, 2);
    pb_ts_wr(g_cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, pb_ts_pool, 2u * (uint32_t)g_ctx_i);
}
static void pb_ts_fin(Target *t) {
    if (!pb_ts_activo()) return;
    pb_ts_wr(g_cmd, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, pb_ts_pool, 2u * (uint32_t)g_ctx_i + 1);
    pb_ts_ok[g_ctx_i] = 1; pb_ts_w[g_ctx_i] = (uint16_t)t->w; pb_ts_h[g_ctx_i] = (uint16_t)t->h;
    pb_ts_tf[g_ctx_i] = (uint8_t)t->tf; pb_ts_res[g_ctx_i] = (uint8_t)(t->resident ? 1 : PB_FB_SOLO_GPU(t) ? 2 : 0);
}
static void pb_ts_lee(int k) {
    if (pb_ts_on <= 0 || !pb_ts_ok[k]) return;
    pb_ts_ok[k] = 0;
    uint64_t v[2];
    if (pb_ts_get(g_dev, pb_ts_pool, 2u * (uint32_t)k, 2, sizeof(v), v, 8, VK_QUERY_RESULT_64_BIT) != VK_SUCCESS || v[1] < v[0]) return;
    double ms = (double)(v[1] - v[0]) * pb_ts_ns / 1e6;
    int i;
    for (i = 0; i < 48 && pb_ts_tab[i].n; i++)
        if (pb_ts_tab[i].w == pb_ts_w[k] && pb_ts_tab[i].h == pb_ts_h[k] && pb_ts_tab[i].tf == pb_ts_tf[k] && pb_ts_tab[i].res == pb_ts_res[k]) break;
    if (i < 48) {
        if (!pb_ts_tab[i].n) { pb_ts_tab[i].w = pb_ts_w[k]; pb_ts_tab[i].h = pb_ts_h[k]; pb_ts_tab[i].tf = pb_ts_tf[k]; pb_ts_tab[i].res = pb_ts_res[k]; }
        pb_ts_tab[i].n++; pb_ts_tab[i].ms += ms;
    }
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    double t = ts.tv_sec + ts.tv_nsec * 1e-9;
    if (pb_ts_t0 == 0) pb_ts_t0 = t;
    if (t - pb_ts_t0 >= 5.0) {
        double dt = t - pb_ts_t0, tot = 0;
        for (i = 0; i < 48 && pb_ts_tab[i].n; i++) tot += pb_ts_tab[i].ms;
        printf("[gputiempo] GPU en escenas %.0f ms/s:", tot / dt);
        for (int pase = 0; pase < 48; pase++) {   /* de mayor a menor */
            int m = -1;
            for (i = 0; i < 48 && pb_ts_tab[i].n; i++) if (pb_ts_tab[i].ms >= 0 && (m < 0 || pb_ts_tab[i].ms > pb_ts_tab[m].ms)) m = i;
            if (m < 0) break;
            printf(" %ux%u/tf%u/%s %.0f/s %.1f ms/s;", pb_ts_tab[m].w, pb_ts_tab[m].h, pb_ts_tab[m].tf,
                   pb_ts_tab[m].res == 1 ? "res" : pb_ts_tab[m].res == 2 ? "gpu" : "mem", pb_ts_tab[m].n / dt, pb_ts_tab[m].ms / dt);
            pb_ts_tab[m].ms = -1;
        }
        printf("\n");
        memset(pb_ts_tab, 0, sizeof(pb_ts_tab)); pb_ts_t0 = t;
    }
}
#else
#define pb_ts_inicio() ((void)0)
#define pb_ts_fin(t) ((void)0)
#define pb_ts_lee(k) ((void)0)
#endif
'''
    a1 = 'void gpu_scene_begin(uint32_t addr, uint32_t w, uint32_t h, uint32_t stride, int load_ds, uint32_t gxm_format,\n'
    a2 = '    vkBeginCommandBuffer(g_cmd, &bi);\n    if (keep) {   /* conserva lo que dibujó la GPU */\n'
    a3 = '        t->stamp = ++scene_stamp;\n    }\n    vkEndCommandBuffer(g_cmd);\n'
    a4 = '    c->busy = 0;\n    Target *t = c->tgt;\n    c->tgt = NULL;\n'
    for a in (a1, a2, a3, a4):
        if s47.count(a) != 1: print('AVISO: parche 47 no aplicado:', a[:50]); ok47 = False
    if ok47:
        s47 = s47.replace(a1, d47 + a1, 1)
        s47 = s47.replace(a2, '    vkBeginCommandBuffer(g_cmd, &bi);\n    pb_ts_inicio();   /* ANDROID p47 */\n    if (keep) {   /* conserva lo que dibujó la GPU */\n', 1)
        s47 = s47.replace(a3, '        t->stamp = ++scene_stamp;\n    }\n    pb_ts_fin(t);   /* ANDROID p47 */\n    vkEndCommandBuffer(g_cmd);\n', 1)
        s47 = s47.replace(a4, '    c->busy = 0;\n    pb_ts_lee((int)(c - g_ctx));   /* ANDROID p47 */\n    Target *t = c->tgt;\n    c->tgt = NULL;\n', 1)
        open(f47, 'w', encoding='utf-8').write(s47); cambios += 1
# 48. Datos de los shaders v3k en UBO en vez de SSBO (2026-12-05). Los uniformes de cada dibujo (vertexData /
#     fragmentData, bindings 2 y 3 del conjunto 0) se declaraban como búfer de almacenamiento y cada invocación
#     los copia al banco `sa`. En el Adreno un UBO va a la memoria de constantes del chip y un SSBO por la caché
#     de texturas: medido con el parche 47, la escena principal (720x408) se lleva ~80 % de la GPU y su coste
#     no depende de la resolución. Mismos datos y mismo diseño (arrays de vec4 con paso 16 valen en std140);
#     rango máximo 64 KB (DYN_SB_RANGE ya lo era). PB_V3K_UBO=1 lo activa.
#     Medido en el S22: imagen correcta pero la escena principal igual (~5 ms): APAGADO por defecto.
f48 = os.path.join(raiz, 'host', 'gpu_vk.c')
s48 = open(f48, encoding='utf-8').read()
if 'pb_v3k_ubo' not in s48:
    ok48 = True
    d48 = ('#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py p48 (datos v3k en UBO; PB_V3K_UBO=0 = SSBO como antes) */\n'
           'int pb_v3k_ubo(void) { static int u = -1; if (u < 0) { const char *e = getenv("PB_V3K_UBO"); u = e && *e ? *e != \'0\' : 0; } return u; }   /* p48: sin ganancia medida (2026-12-05): apagado por defecto */\n'
           '#define PB_SB_DYN (pb_v3k_ubo() ? VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC : VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC)\n'
           '#else\n#define PB_SB_DYN VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC\n#endif\n')
    a1 = '/* Escenas en vuelo (MLB15_ESCENAS_VUELO'
    if s48.count(a1) != 1: ok48 = False; print('AVISO: parche 48 no aplicado (ancla)')
    n_sb = s48.count('VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC')
    if n_sb != 5: ok48 = False; print('AVISO: parche 48 no aplicado: %d usos de STORAGE_BUFFER_DYNAMIC (se esperaban 5)' % n_sb)
    a2 = '    g_mb_cero = cero_d & 8; bi[3] = mb_put(fdata, fbytes_data);\n'
    b2 = a2 + ('#ifdef __ANDROID__   /* p48: un UBO no puede pasar de 64 KB */\n'
               '    if (pb_v3k_ubo()) { if (bi[2].range > 65536) bi[2].range = 65536; if (bi[3].range > 65536) bi[3].range = 65536; }\n'
               '#endif\n')
    if s48.count(a2) != 1: ok48 = False; print('AVISO: parche 48 no aplicado (mb_put)')
    a3 = '    printf("[gpu] tarjeta: %s\\n", props.deviceName);\n'
    b3 = a3 + ('#ifdef __ANDROID__   /* p48 */\n'
               '    printf("[gpu] datos de los shaders v3k en %s (UBO máx %u B, UBO dinámicos por conjunto %u)\\n", pb_v3k_ubo() ? "UBO" : "SSBO",\n'
               '           props.limits.maxUniformBufferRange, props.limits.maxDescriptorSetUniformBuffersDynamic);\n'
               '#endif\n')
    if s48.count(a3) != 1: ok48 = False; print('AVISO: parche 48 no aplicado (tarjeta)')
    if ok48:
        s48 = s48.replace('VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC', 'PB_SB_DYN')
        s48 = s48.replace('#define PB_SB_DYN PB_SB_DYN', '#define PB_SB_DYN VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC')
        s48 = s48.replace(a1, d48 + a1, 1)
        # (la definición recién insertada usa los dos tipos: devolver el de SSBO a su sitio)
        s48 = s48.replace('VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC : PB_SB_DYN)', 'VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC : VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC)')
        s48 = s48.replace(a2, b2, 1).replace(a3, b3, 1)
        open(f48, 'w', encoding='utf-8').write(s48); cambios += 1
cab48 = ('#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py p48 (datos en UBO) */\n'
         'extern "C" int pb_v3k_ubo(void);\n'
         '#define PB_SC_DATOS (pb_v3k_ubo() ? spv::StorageClassUniform : spv::StorageClassStorageBuffer)\n'
         '#else\n#define PB_SC_DATOS spv::StorageClassStorageBuffer\n#endif\n')
for nom48, anc48, usos48 in (('spirv_recompiler.cpp', '#include <shader/usse_translator_types.h>\n', 3),
                             ('usse_utilities.cpp', '#include <bitset>\n', 2)):
    p = os.path.join(raiz, 'v3k', 'src', 'shader', nom48)
    s = open(p, encoding='utf-8').read()
    if 'PB_SC_DATOS' in s: continue
    if s.count(anc48) != 1 or s.count('spv::StorageClassStorageBuffer') != usos48:
        print('AVISO: parche 48 no aplicado (%s: %d usos)' % (nom48, s.count('spv::StorageClassStorageBuffer'))); continue
    s = s.replace('spv::StorageClassStorageBuffer', 'PB_SC_DATOS').replace(anc48, anc48 + cab48, 1)
    s = s.replace('#define PB_SC_DATOS (pb_v3k_ubo() ? spv::StorageClassUniform : PB_SC_DATOS)', '#define PB_SC_DATOS (pb_v3k_ubo() ? spv::StorageClassUniform : spv::StorageClassStorageBuffer)')
    s = s.replace('#define PB_SC_DATOS PB_SC_DATOS', '#define PB_SC_DATOS spv::StorageClassStorageBuffer')
    if nom48 == 'spirv_recompiler.cpp':   # NonWritable es de búferes de almacenamiento
        a = '        b.addDecoration(spv_params.buffer_container, spv::DecorationNonWritable);\n'
        if s.count(a) == 1: s = s.replace(a, '        if (!pb_v3k_ubo()) b.addDecoration(spv_params.buffer_container, spv::DecorationNonWritable);\n', 1)
        else: print('AVISO: parche 48: NonWritable no encontrado')
    open(p, 'w', encoding='utf-8').write(s); cambios += 1
# 49. PB_SPV_CARGA=carpeta (2026-12-05, prueba): si existe carpeta/<gxp>.spv se usa ese SPIR-V en vez del que
#     sale del traductor v3k. Sirve para medir shaders optimizados fuera (spirv-opt -O) sin tocar el traductor.
f49 = os.path.join(raiz, 'host', 'gxm.c')
s49 = open(f49, encoding='utf-8').read()
a49 = '    int m = gpu_module(spv, n);\n    v3k_free(spv);\n'
if 'PB_SPV_CARGA' not in s49:
    if s49.count(a49) != 1: print('AVISO: parche 49 no aplicado (ancla)')
    else:
        b49 = ('#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py p49 (PB_SPV_CARGA=carpeta: SPIR-V sustituto por programa) */\n'
               '    {\n'
               '        const char *carga = env_cached("PB_SPV_CARGA");\n'
               '        if (carga) {\n'
               '            char ruta[512]; snprintf(ruta, sizeof(ruta), "%s/%08X.spv", carga, gxp);\n'
               '            FILE *fc = fopen(ruta, "rb");\n'
               '            if (fc) {\n'
               '                fseek(fc, 0, SEEK_END); long t = ftell(fc); fseek(fc, 0, SEEK_SET);\n'
               '                uint32_t *alt = t > 20 ? (uint32_t *)malloc((size_t)t) : NULL;\n'
               '                if (alt && fread(alt, 1, (size_t)t, fc) == (size_t)t && alt[0] == 0x07230203u) {\n'
               '                    int m2 = gpu_module(alt, (size_t)t / 4);\n'
               '                    if (m2) { static int nc; if (nc++ < 3 || tr()) printf("[v3k] gxp 0x%08X: SPIR-V de %s (%ld B, antes %zu B)\\n", gxp, carga, t, n * 4);\n'
               '                              v3k_free(spv); free(alt); fclose(fc); g_real_ok++; *mod = m2; *out = info; return 1; }\n'
               '                }\n'
               '                free(alt); fclose(fc);\n'
               '            }\n'
               '        }\n'
               '    }\n'
               '#endif\n')
        s49 = s49.replace(a49, b49 + a49, 1)
        open(f49, 'w', encoding='utf-8').write(s49); cambios += 1

# 50. Público «reducido» (2026-12-05): [android] publico=3 (o PB_PUBLICO=3). Como el cartón (atlas cada
#     PB_PUBLICO_CADA fotogramas) y además solo se dibuja una de cada dos figuras de las gradas (cada figura es un
#     instancia del mismo cuadro: se dobla el paso de los datos por instancia y se dibuja la mitad). El cartón solo ahorra CPU; las 47 tandas de figuras (~19 000 índices con
#     descarte de píxeles) cuestan ~2 ms de GPU por fotograma a 285 MHz: así se quita la mitad sin vaciar la grada.
#     publico: 0 sin, 1 completo, 2 cartón, 3 reducido.
f50 = os.path.join(raiz, 'host', 'gxm.c')
s50 = open(f50, encoding='utf-8').read()
if 'g_pb_mitad' not in s50:
    rep50 = [
        ('static void draw_v3k(Ctx *c, VProg *v, FProg *f, int fv,',
         '#ifdef __ANDROID__\nstatic int g_pb_mitad;   /* ANDROID p50: el draw en curso es de figuras del público y va a la mitad */\n#endif\n'
         'static void draw_v3k(Ctx *c, VProg *v, FProg *f, int fv,'),
        ('        for (uint32_t i = 0; i < icount; i++) g_idx[i] = g_vsrc[g_idx[i]] - crudo_lo;\n    if (crudo) g_crudo_si++; else g_crudo_no++;\n',
         '        for (uint32_t i = 0; i < icount; i++) g_idx[i] = g_vsrc[g_idx[i]] - crudo_lo;\n'
         '#ifdef __ANDROID__   /* p50: público reducido. Cada figura es una instancia del mismo cuadro: con el paso de los datos\n'
         '                      * por instancia al doble y la mitad de instancias se dibuja una figura de cada dos. */\n'
         '    if (g_pb_mitad && crudo && ninst > 1) {\n'
         '        int hay = 0;\n'
         '        for (int b = 0; b < clay.nbind && b < GPU_VLAY_MAXB; b++) if (clay.inst[b]) { hay = clay.stride[b] < 32768; if (!hay) break; }\n'
         '        if (hay) {\n'
         '            for (int b = 0; b < clay.nbind && b < GPU_VLAY_MAXB; b++) if (clay.inst[b]) clay.stride[b] *= 2;\n'
         '            ninst = (ninst + 1) / 2;\n'
         '            nv = nvb * ninst;\n'
         '        }\n'
         '    }\n'
         '#endif\n'
         '    if (crudo) g_crudo_si++; else g_crudo_no++;\n'),
        ('    static int on = -1, cada = 10;   /* ANDROID p43: on = 1 sin público, 2 cartón, 0 completo */\n',
         '    static int on = -1, cada = 10;   /* ANDROID p43: on = 1 sin público, 2 cartón, 0 completo; p50: 3 reducido */\n'
         '    g_pb_mitad = 0;\n'),
        ('        on = v == 2 ? 2 : v == 0 ? 1 : 0;\n',
         '        on = v == 3 ? 3 : v == 2 ? 2 : v == 0 ? 1 : 0;\n'),
        ('    if (!on) return 0;\n    uint32_t t = gpu_target_addr();\n',
         '    if (on == 3) { static int dicho; if (!dicho++) puts("[publico] reducido: la mitad de las figuras, atlas como el carton"); }\n'
         '    if (!on) return 0;\n    uint32_t t = gpu_target_addr();\n'),
        ('    if (!cache[h].es) return 0;\n    uint32_t p = gxp_find(f->gxp, "CrowdSpriteTextureSampler");\n',
         '    if (!cache[h].es) return 0;\n    g_pb_mitad = on == 3;\n    uint32_t p = gxp_find(f->gxp, "CrowdSpriteTextureSampler");\n'),
    ]
    ok50 = all(s50.count(a) == 1 for a, b in rep50)
    if not ok50: print('AVISO: parche 50 no aplicado:', [a[:50] for a, b in rep50 if s50.count(a) != 1])
    else:
        for a, b in rep50: s50 = s50.replace(a, b, 1)
        open(f50, 'w', encoding='utf-8').write(s50); cambios += 1

# 51. Arranque directo al menú principal (2026-12-05): [android] arranque_rapido=1 (por defecto; 0 = como el
#     original) o PB_ARRANQUE_RAPIDO. Con guion de pruebas (MLB15_PAD_GUION) va como el original, porque los guiones
#     esperan la pantalla de título. Tres cosas:
#     a) Logos (aviso, Sony, San Diego Studio, MLB 15): la máquina de estados de sub_8103010C tiene la fase en
#        0x81E4FB38 (0 espera, 1 fundido de entrada, 2 logo quieto, 3 fundido de salida, 4 terminados, 5 fin). Los
#        fundidos van por fotogramas (~42 cada uno), así que en cada fotograma, mientras la fase sea 0-3, se pone a 4:
#        no se dibuja ningún logo.
#     b) sub_81001B7A duerme hasta que el arranque lleve 5 s (tiempo mínimo del aviso, que con los logos ya se
#        cumplía): sin logos era pantalla negra. Se salta esa pausa una vez (hilo principal, primeros 30 s).
#     c) Pantalla de título: el juego ya trae la acción «SkipTitleOnWarmBoot» (sub_810393AE, lanza
#        «TitleScreen_ToMain»), que en frío no actúa porque el byte +0xA5 del objeto vale 1. Se llama por la tabla de
#        acciones (llamada indirecta): un gancho pone ese byte a 0 y el juego entra solo al menú principal.
#     Medido: menú principal a los 7,5 s (antes 39 s).
f51 = os.path.join(raiz, 'host', 'hle_display.c')
s51 = open(f51, encoding='utf-8').read()
if 'pb_arranque_rapido' not in s51:
    a1 = 'unsigned port_display_frames(void) { return g_frames; }\n'
    d1 = r'''#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py p51 (arranque rápido: logos al instante) */
int pb_arranque_rapido_on(void) {
    static int on = -1;
    if (on < 0) {
        extern int launcher_ini_int(const char *section, const char *key, int def);
        const char *e = getenv("PB_ARRANQUE_RAPIDO");
        /* con guion de pruebas (MLB15_PAD_GUION) el arranque es el original: los guiones esperan la pantalla de título */
        on = e && *e ? atoi(e) != 0 : getenv("MLB15_PAD_GUION") ? 0 : launcher_ini_int("android", "arranque_rapido", 1) != 0;
    }
    return on;
}
static void pb_arranque_rapido(void) {
    static int activo = -1;
    if (activo < 0) { activo = pb_arranque_rapido_on(); if (activo) printf("[arranque] rápido: sin logos\n"); }
    if (!activo) return;
    uint32_t st = vita_read32(0x81E4FB38u);
    if (st == 5 || g_frames > 3000) {   /* la máquina de los logos ya pasó por «terminados» */
        printf("[arranque] logos saltados (fase %u) en el fotograma %u\n", st, g_frames);
        activo = 0; return;
    }
    if (st <= 3) vita_write32(0x81E4FB38u, 4);   /* fase 4 = logos terminados: no se dibuja ninguno */
}
#endif
'''
    a2 = '    g_frames++;\n'
    b2 = a2 + '#ifdef __ANDROID__\n    pb_arranque_rapido();   /* p51 */\n#endif\n'
    if s51.count(a1) != 1 or s51.count(a2) != 1: print('AVISO: parche 51 no aplicado (hle_display.c)')
    else:
        s51 = s51.replace(a1, a1 + d1, 1).replace(a2, b2, 1)
        open(f51, 'w', encoding='utf-8').write(s51); cambios += 1
f51b = os.path.join(raiz, 'host', 'hle_mlb15.c')
s51b = open(f51b, encoding='utf-8').read()
if 'p51 (arranque rápido: sin los 5 s' not in s51b:
    a3 = 'void vita_hle_sceKernelDelayThread(void) {\n    TRACE("sceKernelDelayThread");\n'
    b3 = a3 + r'''#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py p51 (arranque rápido: sin los 5 s mínimos del aviso) */
    {   /* sub_81001B7A duerme hasta que el arranque lleve 5 s (5 001 000 us menos lo que ya pasó): era el tiempo
         * mínimo del aviso de epilepsia, que con los logos sí se cumplía. Sin logos es pantalla negra: se salta
         * una vez, solo en el hilo principal, en los primeros 30 s. */
        extern int pb_arranque_rapido_on(void);
        extern const char *port_current_thread_name(void);
        static uint64_t t0; static int hecho;
        uint64_t a = now_us(); if (!t0) t0 = a;
        if (!hecho && r0 >= 1000000u && r0 <= 5001000u && a - t0 < 30000000ull && pb_arranque_rapido_on()) {
            const char *t = port_current_thread_name();
            if (t && !strcmp(t, "main")) { hecho = 1; printf("[arranque] pausa de %u us del hilo principal saltada\n", r0); r0 = 0; return; }
        }
    }
#endif
'''
    if s51b.count(a3) != 1: print('AVISO: parche 51 no aplicado (hle_mlb15.c)')
    else:
        s51b = s51b.replace(a3, b3, 1)
        open(f51b, 'w', encoding='utf-8').write(s51b); cambios += 1
f51c = os.path.join(raiz, 'host', 'hooks.c')
s51c = open(f51c, encoding='utf-8').read()
if 'gancho_titulo' not in s51c:
    a4 = 'void port_hooks_init(void) {\n'
    b4 = r'''#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py p51 (arranque rápido: SkipTitleOnWarmBoot también en frío) */
static vita_fn g_titulo_orig;
static void gancho_titulo(void) {
    extern int pb_arranque_rapido_on(void);
    uint32_t obj = r0, a5 = vita_read8(obj + 0xA5);
    if (pb_arranque_rapido_on()) vita_write8(obj + 0xA5, 0);
    g_titulo_orig();
    printf("[arranque] SkipTitleOnWarmBoot: objeto 0x%08X, +0xA5 era %u -> devuelve %u\n", obj, a5, r0);
    fflush(stdout);
}
#endif
void port_hooks_init(void) {
#ifdef __ANDROID__
    g_titulo_orig = vita_dispatch_lookup(0x810393AE);
    if (g_titulo_orig) vita_dispatch_override(0x810393AE, gancho_titulo);
    printf("[arranque] gancho del título: %s\n", g_titulo_orig ? "instalado" : "no encontrado");
#endif
'''
    if s51c.count(a4) != 1: print('AVISO: parche 51 no aplicado (hooks.c)')
    else:
        s51c = s51c.replace(a4, b4, 1)
        open(f51c, 'w', encoding='utf-8').write(s51c); cambios += 1

# 52. Tope de la espera de los semáforos sondeados (2026-12-13, plan de optimización, fase 1). Kinematics, KineCore,
#     MultiTask y DataStream preguntan con espera 0 y duermen 1-2-4 ms en la variable de condición (despiertan al
#     instante si alguien hace Signal). Medido (`medir_f0_base`): ~4 800 de los ~8 300 despertares por segundo del
#     juego son de esos hilos. `PB_SEMA_TOPE=ms` cambia el último escalón (4 por defecto, como antes).
f52 = os.path.join(raiz, 'host', 'hle_kernel.c')
s52 = open(f52, encoding='utf-8').read()
if 'pb_sema_ms' not in s52:
    a1 = "SleepConditionVariableCS(&o->cv, &o->cs, ++t_failed_polls < 3 ? 1 : t_failed_polls < 40 ? 2 : 4);"
    b1 = "SleepConditionVariableCS(&o->cv, &o->cs, pb_sema_ms(++t_failed_polls));"
    a2 = "void vita_hle_sceKernelWaitSema(void) {\n"
    b2 = r"""#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py p52 (tope de la espera de los semáforos sondeados) */
static DWORD pb_sema_ms(unsigned n) {
    static int tope = -1;
    if (tope < 0) {
        const char *e = getenv("PB_SEMA_TOPE");
        tope = e && *e ? atoi(e) : 4;
        if (tope < 1) tope = 1;
        printf("[sema] tope de espera de los sondeos: %d ms\n", tope);
    }
    return n < 3 ? 1 : n < 40 ? 2 : (DWORD)tope;
}
#endif
void vita_hle_sceKernelWaitSema(void) {
"""
    if s52.count(a1) != 1 or s52.count(a2) != 1: print('AVISO: parche 52 no aplicado (hle_kernel.c)')
    else:
        s52 = s52.replace(a1, b1, 1).replace(a2, b2, 1)
        open(f52, 'w', encoding='utf-8').write(s52); cambios += 1

# 53. Caché de índices en la GPU (2026-12-13, plan de optimización, fase 3). Cada dibujo recorría sus índices 4-5 veces
#     (mínimo/máximo, convertir, renumerar, lista de triángulos, copia a la cola y copia al búfer de índices: ~22 M/s).
#     Ahora los índices del juego se suben una vez (16 bits si el juego los tiene en 16) a un búfer propio, se guardan
#     su mínimo/máximo y en el dibujo crudo se usa vertexOffset = -mínimo en vez de restar a cada índice. Misma
#     política que la caché de vértices (p21): clave puntero+tamaño, huella de comprobación, estable tras 8 iguales,
#     dinámico tras 3 cambios. Además, con índices en rango compacto ya no se recorre g_vsrc para buscar mín/máx ni se
#     renumera (era la identidad). `PB_SIN_CACHE_INDICES=1` la quita.
def r53(s, a, b, nombre):
    global ok53
    if s.count(a) != 1:
        print(f'AVISO: parche 53 no aplicado ({nombre}: {s.count(a)} coincidencias)'); ok53 = False; return s
    return s.replace(a, b, 1)
fg53 = os.path.join(raiz, 'host', 'gpu_vk.c')
fx53 = os.path.join(raiz, 'host', 'gxm.c')
g53 = open(fg53, encoding='utf-8').read()
x53 = open(fx53, encoding='utf-8').read()
if 'gpu_ic_busca' not in g53 and 'gpu_ic_busca' not in x53:
    ok53 = True
    # --- gpu_vk.c ---
    g53 = r53(g53, "static void vb_normal(void) {   /* antes de un dibujo del camino viejo: binding 0 = g_vb desde 0 */\n",
r"""#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py p53 (caché de índices) */
static int g_ib_otro;   /* 0: g_ib enlazado; 1/2: la caché de índices (16/32 bits) */
static void ib_normal(void) {
    if (!g_ib_otro) return;
    vkCmdBindIndexBuffer(g_cmd, g_ib.buf, 0, VK_INDEX_TYPE_UINT32);
    g_ib_otro = 0;
}
#else
#define ib_normal() ((void)0)
#endif
static void vb_normal(void) {   /* antes de un dibujo del camino viejo: binding 0 = g_vb desde 0 */
    ib_normal();
""", 'vb_normal')
    g53 = r53(g53, "    vkCmdBindIndexBuffer(g_cmd, g_ib.buf, 0, VK_INDEX_TYPE_UINT32);\n    /* el mutex queda tomado",
"""    vkCmdBindIndexBuffer(g_cmd, g_ib.buf, 0, VK_INDEX_TYPE_UINT32);
#ifdef __ANDROID__
    g_ib_otro = 0;
#endif
    /* el mutex queda tomado""", 'escena')
    g53 = r53(g53, "static void vc_inicio_escena(void) { if (g_vc_lleno) { ctx_complete_all(); g_vc_gen++; g_vc_off = 0; g_vc_lleno = 0; } }\n",
r"""static uint32_t g_ic_off, g_ic_gen = 1;   /* p53: caché de índices */
static int g_ic_lleno;
static void vc_inicio_escena(void) {
    if (g_vc_lleno || g_ic_lleno) ctx_complete_all();
    if (g_vc_lleno) { g_vc_gen++; g_vc_off = 0; g_vc_lleno = 0; }
    if (g_ic_lleno) { g_ic_gen++; g_ic_off = 0; g_ic_lleno = 0; }
}
""", 'vc_inicio_escena')
    g53 = r53(g53, "    *buf = g_vc.buf; *off = e->off; return 1;\n}\n#endif\nstatic void draw_v3k_x(",
r"""    *buf = g_vc.buf; *off = e->off; return 1;
}
/* p53: caché de índices. El hilo de dibujo la consulta (gpu_ic_busca) y escribe en ella; el hilo GPU solo enlaza. */
#define IC_SIZE (16u << 20)
#define IC_ENT  16384
typedef struct { const uint8_t *p; uint32_t n, off, hash, estable, chk, gen, cambios, ni, lo, hi; uint8_t dinamico, clave; } IcEnt;
static Buffer g_icb;
static int g_ic_on = -1;
static IcEnt g_ice[IC_ENT];
unsigned long g_ic_si, g_ic_no, g_ic_din;
static struct { uint32_t off, ni, t16, listo; int32_t vtx; } g_ic_sel;   /* lo último encontrado (hilo de dibujo) */
static struct { int on; uint32_t off, t16; int32_t vtx; } g_ic_cur;      /* el dibujo que se envía ahora (draw_v3k_x) */
/* Lista de triángulos con los valores originales (sin restar el mínimo) en la caché; también su mínimo/máximo. */
static int ic_copia(IcEnt *e, const uint8_t *ip, uint32_t icount, int u32, uint32_t ptype) {
    uint32_t sz = u32 ? 4u : 2u;
    uint32_t nt = ptype == 0 ? icount / 3 * 3 : icount >= 3 ? (icount - 2) * 3 : 0;
    if (!nt) return 0;
    uint32_t off = (g_ic_off + 15u) & ~15u;
    if (off + nt * sz > IC_SIZE) { g_ic_lleno = 1; return 0; }   /* lleno: se vacía al empezar la escena siguiente */
    uint8_t *dst = (uint8_t *)g_icb.ptr + off;
    uint32_t lo = 0xFFFFFFFFu, hi = 0;
    if (u32) {
        for (uint32_t i = 0; i < icount; i++) { uint32_t x; memcpy(&x, ip + 4 * i, 4); if (x < lo) lo = x; if (x > hi) hi = x; }
        uint32_t *d = (uint32_t *)dst, k = 0;
        if (ptype == 0) memcpy(dst, ip, (size_t)nt * 4u);
        else for (uint32_t i = 0; i + 2 < icount; i++) {
            uint32_t a0, a1, a2;
            if (ptype == 3) { memcpy(&a0, ip + 4 * i, 4); memcpy(&a1, ip + 4 * (i + 1), 4); if (i & 1) { uint32_t t = a0; a0 = a1; a1 = t; } }
            else { memcpy(&a0, ip, 4); memcpy(&a1, ip + 4 * (i + 1), 4); }
            memcpy(&a2, ip + 4 * (i + 2), 4);
            d[k++] = a0; d[k++] = a1; d[k++] = a2;
        }
    } else {
        const uint16_t *h = (const uint16_t *)ip;
        for (uint32_t i = 0; i < icount; i++) { uint32_t x = h[i]; if (x < lo) lo = x; if (x > hi) hi = x; }
        uint16_t *d = (uint16_t *)dst; uint32_t k = 0;
        if (ptype == 0) memcpy(dst, ip, (size_t)nt * 2u);
        else if (ptype == 3) for (uint32_t i = 0; i + 2 < icount; i++) {
            uint16_t a0 = h[i], a1 = h[i + 1];
            if (i & 1) { uint16_t t = a0; a0 = a1; a1 = t; }
            d[k++] = a0; d[k++] = a1; d[k++] = h[i + 2];
        } else for (uint32_t i = 1; i + 1 < icount; i++) { d[k++] = h[0]; d[k++] = h[i]; d[k++] = h[i + 1]; }
    }
    e->off = off; e->gen = g_ic_gen; e->ni = nt; e->lo = lo; e->hi = hi;
    g_ic_off = off + nt * sz;
    return 1;
}
int gpu_ic_busca(const uint8_t *ip, uint32_t icount, int u32, uint32_t ptype, uint32_t *lo, uint32_t *hi, uint32_t *ni) {
    g_ic_sel.listo = 0;
    if (g_ic_on < 0) {
        const char *ev = getenv("PB_SIN_CACHE_INDICES");
        g_ic_on = !(ev && *ev == '1') && buffer_new(&g_icb, IC_SIZE, VK_BUFFER_USAGE_INDEX_BUFFER_BIT);
        printf("[icache] caché de índices: %s\n", g_ic_on ? "sí" : "no");
    }
    if (!g_ic_on || !g_ok || !ip || icount < 3) return 0;
    { static unsigned long nn; if (++nn % 60000 == 0) printf("[icache] aciertos %lu, copias %lu, dinamicos %lu, usado %u KB\n", g_ic_si, g_ic_no, g_ic_din, g_ic_off >> 10); }
    extern unsigned port_display_frames(void);
    uint32_t fr = port_display_frames();
    uint32_t n = icount * (u32 ? 4u : 2u);
    uint8_t clave = (uint8_t)(ptype | (u32 ? 8u : 0u));
    uint32_t h = (uint32_t)((((uintptr_t)ip >> 1) ^ n * 2654435761u) * 0x9E3779B1u) & (IC_ENT - 1);
    IcEnt *e = NULL, *libre = NULL;
    for (int k = 0; k < 8; k++) {
        IcEnt *c = &g_ice[(h + (uint32_t)k) & (IC_ENT - 1)];
        if (c->p == ip && c->n == n && c->clave == clave) { e = c; break; }
        if (!c->p && !libre) libre = c;
    }
    if (!e) {
        if (!libre) libre = &g_ice[h];   /* sustituir */
        e = libre; memset(e, 0, sizeof(*e)); e->p = ip; e->n = n; e->clave = clave;
        e->hash = vc_hash(ip, n); e->chk = fr;
        if (!ic_copia(e, ip, icount, u32, ptype)) { e->p = NULL; return 0; }
        g_ic_no++;
        goto listo;
    }
    if (e->dinamico) { g_ic_din++; return 0; }
    if (e->gen == g_ic_gen && e->estable >= 8 && fr - e->chk < 8) { g_ic_si++; goto listo; }
    {
        uint32_t x = vc_hash(ip, n);
        e->chk = fr;
        if (x == e->hash && e->gen == g_ic_gen) { e->estable++; g_ic_si++; goto listo; }
        if (x != e->hash) { e->hash = x; e->estable = 0; if (++e->cambios >= 3) { e->dinamico = 1; g_ic_din++; return 0; } }
        if (!ic_copia(e, ip, icount, u32, ptype)) return 0;
        g_ic_no++;
    }
listo:
    *lo = e->lo; *hi = e->hi; *ni = e->ni;
    g_ic_sel.off = e->off; g_ic_sel.ni = e->ni; g_ic_sel.t16 = !u32;
    return 1;
}
/* El próximo gpu_draw_v3k_crudo usa lo encontrado con vertexOffset = vtx (-mínimo). */
void gpu_ic_usar(int32_t vtx) { g_ic_sel.vtx = vtx; g_ic_sel.listo = 1; }
#endif
static void draw_v3k_x(""", 'ic')
    g53 = r53(g53, "    uint32_t vbytes = nv * stride, ibytes = ni * 4u;\n    uint16_t vlay = 0;\n",
"""    uint32_t vbytes = nv * stride, ibytes = ni * 4u;
#ifdef __ANDROID__
    if (g_ic_cur.on) ibytes = 0;   /* p53: los índices ya están en la caché */
#endif
    uint16_t vlay = 0;
""", 'ibytes')
    g53 = r53(g53, "    memcpy((uint8_t *)g_ib.ptr + g_ib_off, idx, ibytes);\n    double e7 = prof_now();",
"""    if (ibytes) memcpy((uint8_t *)g_ib.ptr + g_ib_off, idx, ibytes);
    double e7 = prof_now();""", 'memcpy ib')
    g53 = r53(g53, "        g_vb_crudo = 1;\n        vkCmdDrawIndexed(g_cmd, ni, ninst, g_ib_off / 4u, 0, 0);\n",
"""        g_vb_crudo = 1;
#ifdef __ANDROID__
        if (g_ic_cur.on) {   /* p53 */
            int quiere = g_ic_cur.t16 ? 1 : 2;
            if (g_ib_otro != quiere) {
                vkCmdBindIndexBuffer(g_cmd, g_icb.buf, 0, g_ic_cur.t16 ? VK_INDEX_TYPE_UINT16 : VK_INDEX_TYPE_UINT32);
                g_ib_otro = quiere;
            }
            vkCmdDrawIndexed(g_cmd, ni, ninst, g_ic_cur.off / (g_ic_cur.t16 ? 2u : 4u), g_ic_cur.vtx, 0);
        } else {
            ib_normal();
            vkCmdDrawIndexed(g_cmd, ni, ninst, g_ib_off / 4u, 0, 0);
        }
#else
        vkCmdDrawIndexed(g_cmd, ni, ninst, g_ib_off / 4u, 0, 0);
#endif
""", 'drawindexed')
    g53 = r53(g53, "    uint32_t texmask;\n    GpuTexture tex[16];\n} CqDraw;",
"""    uint32_t texmask;
    GpuTexture tex[16];
    uint32_t ic_on, ic_off, ic_t16; int32_t ic_vtx;   /* p53 */
} CqDraw;""", 'CqDraw')
    g53 = r53(g53, "        g_pre_activo = 1;\n        gpu_draw_v3k_crudo_impl(",
"""        g_pre_activo = 1;
        g_ic_cur.on = (int)r->ic_on; g_ic_cur.off = r->ic_off; g_ic_cur.t16 = r->ic_t16; g_ic_cur.vtx = r->ic_vtx;
        gpu_draw_v3k_crudo_impl(""", 'cq_ejecuta 1')
    g53 = r53(g53, "        g_pre_activo = 0;\n    } else if (r->tipo == CQ_V3K) {",
"""        g_pre_activo = 0;
        g_ic_cur.on = 0;
    } else if (r->tipo == CQ_V3K) {""", 'cq_ejecuta 2')
    g53 = r53(g53, "    if (g_vc_lleno) {   /* caché de vértices llena: vaciar con todo parado */",
                   "    if (g_vc_lleno || g_ic_lleno) {   /* caché de vértices o de índices llena: vaciar con todo parado */", 'lleno')
    g53 = r53(g53, """    if (g_pb_soy_gpu || !cq_activo() || !g_ok || !(pb_async_activo() ? g_pb_en_escena : g_cur != NULL) || !lay) {
        cq_vacia();
        gpu_draw_v3k_crudo_impl(d, vsm, fsm, nloc, lay, bdata, bbytes, ninst, nv, idx, ni, vinfo, vinfo_bytes, finfo,
                                finfo_bytes, vdata, vbytes_data, fdata, fbytes_data, viewport, tex);
        return;
    }""", """    int ic = (int)g_ic_sel.listo;   /* p53: índices en la caché (gpu_ic_usar justo antes) */
    g_ic_sel.listo = 0;
    if (g_pb_soy_gpu || !cq_activo() || !g_ok || !(pb_async_activo() ? g_pb_en_escena : g_cur != NULL) || !lay) {
        cq_vacia();
        if (ic) { g_ic_cur.on = 1; g_ic_cur.off = g_ic_sel.off; g_ic_cur.t16 = g_ic_sel.t16; g_ic_cur.vtx = g_ic_sel.vtx; }
        gpu_draw_v3k_crudo_impl(d, vsm, fsm, nloc, lay, bdata, bbytes, ninst, nv, idx, ni, vinfo, vinfo_bytes, finfo,
                                finfo_bytes, vdata, vbytes_data, fdata, fbytes_data, viewport, tex);
        g_ic_cur.on = 0;
        return;
    }""", 'crudo sincrono')
    g53 = r53(g53, "    uint8_t *p = cq_nuevo(CQ_CRUDO, d, vsm, fsm, nloc, idx, ni, vinfo,",
                   "    uint8_t *p = cq_nuevo(CQ_CRUDO, d, vsm, fsm, nloc, idx, ic ? 0u : ni, vinfo,", 'cq_nuevo')
    g53 = r53(g53, "    r->lay = *lay; r->ninst = ninst; r->nv = nv;\n",
"""    r->lay = *lay; r->ninst = ninst; r->nv = nv;
    r->ni = ni; r->ic_on = (uint32_t)ic; r->ic_off = g_ic_sel.off; r->ic_t16 = g_ic_sel.t16; r->ic_vtx = g_ic_sel.vtx;
""", 'registro')
    # --- gxm.c ---
    x53 = r53(x53, "/* Índices g_idx (icount por instancia) a lista de triángulos en g_tri (tiras y\n",
r"""#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py p53 (caché de índices) */
static int g_pb_rango;              /* índices en rango compacto: g_vsrc[i] = g_pb_rlo + i y g_idx = original - g_pb_rlo */
static uint32_t g_pb_rlo;
static int g_ic_pend, g_ic_hit;     /* índices en la caché de la GPU: g_idx/g_vsrc aún sin rellenar */
static const uint8_t *g_ic_ip;
static int g_ic_u32;
static uint32_t g_ic_n, g_ic_nvb, g_ic_ni;
extern int gpu_ic_busca(const uint8_t *ip, uint32_t icount, int u32, uint32_t ptype, uint32_t *lo, uint32_t *hi, uint32_t *ni);
extern void gpu_ic_usar(int32_t vtx);
/* Para los caminos que sí usan g_idx/g_vsrc (no crudos, genérico, sombras). */
static void pb_ic_materializa(void) {
    if (!g_ic_pend) return;
    g_ic_pend = 0;
    uint32_t lo = g_pb_rlo;
    for (uint32_t i = 0; i < g_ic_nvb; i++) g_vsrc[i] = lo + i;
    if (g_ic_u32) { for (uint32_t i = 0; i < g_ic_n; i++) { uint32_t x; memcpy(&x, g_ic_ip + 4 * i, 4); g_idx[i] = x - lo; } }
    else { const uint16_t *h16 = (const uint16_t *)g_ic_ip; for (uint32_t i = 0; i < g_ic_n; i++) g_idx[i] = (uint32_t)h16[i] - lo; }
}
#endif
/* Índices g_idx (icount por instancia) a lista de triángulos en g_tri (tiras y
""", 'decl')
    x53 = r53(x53, "static uint32_t build_tris(uint32_t ptype, uint32_t icount, uint32_t nvb, uint32_t ninst) {\n    uint32_t nt = 0;\n",
"""static uint32_t build_tris(uint32_t ptype, uint32_t icount, uint32_t nvb, uint32_t ninst) {
    uint32_t nt = 0;
#ifdef __ANDROID__
    pb_ic_materializa();
#endif
""", 'build_tris')
    x53 = r53(x53, "    uint32_t lo = maxsrc;\n    for (uint32_t i = 0; i < nvb; i++) if (g_vsrc[i] < lo) lo = g_vsrc[i];\n",
"""    uint32_t lo = maxsrc;
#ifdef __ANDROID__
    if (g_pb_rango) lo = g_pb_rlo; else   /* p53 */
#endif
    for (uint32_t i = 0; i < nvb; i++) if (g_vsrc[i] < lo) lo = g_vsrc[i];
""", 'prepara lo')
    x53 = r53(x53, """    if (crudo == 2)   /* rango seguido: índices = original - lo (g_idx tenía la posición en g_vsrc) */
        for (uint32_t i = 0; i < icount; i++) g_idx[i] = g_vsrc[g_idx[i]] - crudo_lo;
""", """#ifdef __ANDROID__
    int pb_ic = 0;   /* p53 */
    if (g_ic_pend) { if (crudo == 2 && g_ic_hit) pb_ic = 1; else pb_ic_materializa(); }
    if (crudo == 2 && !g_pb_rango)   /* con rango compacto ya es original - lo */
#else
    if (crudo == 2)   /* rango seguido: índices = original - lo (g_idx tenía la posición en g_vsrc) */
#endif
        for (uint32_t i = 0; i < icount; i++) g_idx[i] = g_vsrc[g_idx[i]] - crudo_lo;
""", 'renumera')
    x53 = r53(x53, "    uint32_t nt = build_tris(ptype, icount, nvb, crudo ? 1 : ninst);   /* crudo: instancias de verdad (vkCmdDrawIndexed) */\n",
"""#ifdef __ANDROID__
    uint32_t nt = pb_ic ? g_ic_ni : build_tris(ptype, icount, nvb, crudo ? 1 : ninst);   /* p53 */
#else
    uint32_t nt = build_tris(ptype, icount, nvb, crudo ? 1 : ninst);   /* crudo: instancias de verdad (vkCmdDrawIndexed) */
#endif
""", 'nt')
    x53 = r53(x53, "    if (crudo)\n        gpu_draw_v3k_crudo(&d, v->v3k_mod,",
"""#ifdef __ANDROID__
    if (crudo && pb_ic) gpu_ic_usar(-(int32_t)g_pb_rlo);   /* p53 */
#endif
    if (crudo)
        gpu_draw_v3k_crudo(&d, v->v3k_mod,""", 'usar')
    x53 = r53(x53, """    {
        uint32_t lo = 0xFFFFFFFFu, hi = 0;
        if (u32) { for (uint32_t i = 0; i < icount; i++) { uint32_t x; memcpy(&x, ip + 4 * i, 4); if (x < lo) lo = x; if (x > hi) hi = x; } }
        else { const uint16_t *h16 = (const uint16_t *)ip; for (uint32_t i = 0; i < icount; i++) { uint32_t x = h16[i]; if (x < lo) lo = x; if (x > hi) hi = x; } }
        if (icount && hi < MAX_INDEX_VALUE && hi - lo < MAX_DRAW_VERTS && hi - lo + 1 <= icount + icount / 2 + 64) {
            nvb = hi - lo + 1;
""", """    g_pb_rango = 0; g_ic_pend = 0; g_ic_hit = 0;   /* p53 */
    {
        uint32_t lo = 0xFFFFFFFFu, hi = 0;
        int ich = crudo_permitido() && !rec_on() && !scene_dump() && gpu_ic_busca(ip, icount, u32, ptype, &lo, &hi, &g_ic_ni);
        if (ich) {}   /* p53: mínimo/máximo guardados con la caché */
        else if (u32) { for (uint32_t i = 0; i < icount; i++) { uint32_t x; memcpy(&x, ip + 4 * i, 4); if (x < lo) lo = x; if (x > hi) hi = x; } }
        else { const uint16_t *h16 = (const uint16_t *)ip; for (uint32_t i = 0; i < icount; i++) { uint32_t x = h16[i]; if (x < lo) lo = x; if (x > hi) hi = x; } }
        if (icount && hi < MAX_INDEX_VALUE && hi - lo < MAX_DRAW_VERTS && hi - lo + 1 <= icount + icount / 2 + 64) {
            nvb = hi - lo + 1;
            g_pb_rango = 1; g_pb_rlo = lo;
            if (ich) { g_ic_pend = g_ic_hit = 1; g_ic_ip = ip; g_ic_u32 = u32; g_ic_n = icount; g_ic_nvb = nvb; goto indices_listos; }
""", 'minmax')
    x53 = r53(x53, "    uint32_t maxsrc = 0;\n    for (uint32_t i = 0; i < nvb; i++) if (g_vsrc[i] > maxsrc) maxsrc = g_vsrc[i];\n    if (nvb > MAX_DRAW_VERTS)",
"""    uint32_t maxsrc = 0;
#ifdef __ANDROID__
    if (g_pb_rango) maxsrc = g_pb_rlo + nvb - 1; else   /* p53 */
#endif
    for (uint32_t i = 0; i < nvb; i++) if (g_vsrc[i] > maxsrc) maxsrc = g_vsrc[i];
    if (nvb > MAX_DRAW_VERTS)""", 'maxsrc')
    x53 = r53(x53, "        if (raw) return;   /* el camino genérico no sabe escribir U16x4 */\n    }\n",
"""        if (raw) return;   /* el camino genérico no sabe escribir U16x4 */
    }
#ifdef __ANDROID__
    pb_ic_materializa();   /* p53: draw_real y el genérico leen g_vsrc/g_idx */
#endif
""", 'generico')
    if ok53:
        open(fg53, 'w', encoding='utf-8').write(g53); open(fx53, 'w', encoding='utf-8').write(x53); cambios += 1

# 54. Vértices que la tarjeta no lee, reempaquetados una vez (2026-12-16, plan de optimización, fase 4). El ~20 % de los
#     dibujos iba por el camino viejo (cada vértice a vec4 float en la CPU, 15-20 us por dibujo frente a 0,3 us) porque
#     el Adreno no lee 3 componentes de 8 bits (U8x3) o porque el registro está desalineado (F16x4 + U8x3 = 11 bytes).
#     Medido: esos vértices no cambian entre fotogramas. Se copian a un registro alineado a 4 (3 componentes pasan a 4
#     con w = 1; U8/S8 sin normalizar, que el Adreno 730 tampoco lee con 4, a F16, exacto; el resto a F32) en memoria propia y siguen por el camino crudo y la caché de vértices (p21). Las direcciones no se
#     reutilizan hasta que la caché de vértices se vacía (gpu_vc_pide_vaciar). `PB_SIN_REEMPAQUE=1` lo quita.
def r54(s, a, b, nombre):
    global ok54
    if s.count(a) != 1:
        print(f'AVISO: parche 54 no aplicado ({nombre}: {s.count(a)} coincidencias)'); ok54 = False; return s
    return s.replace(a, b, 1)
g54 = open(fg53, encoding='utf-8').read()
x54 = open(fx53, encoding='utf-8').read()
if 'gpu_vc_pide_vaciar' not in g54 and 'gpu_vc_pide_vaciar' not in x54:
    ok54 = True
    g54 = r54(g54, "static int g_vc_on = -1;\n", """static int g_vc_on = -1;
uint32_t gpu_vc_gen(void) { return g_vc_gen; }   /* p54 */
void gpu_vc_pide_vaciar(void) { g_vc_lleno = 1; }
""", 'gen')
    x54 = r54(x54, "/* Devuelve 1 (vértices en el orden de g_vsrc), 2 (rango seguido", r"""#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py p54 (vértices reempaquetados) */
extern uint32_t gpu_vc_gen(void);
extern void gpu_vc_pide_vaciar(void);
#define RE_SIZE (32u << 20)
#define RE_ENT  8192
typedef struct { uint8_t n, stride; struct { uint8_t fmt, comps, off; uint16_t src; } a[16]; } ReForma;
typedef struct { const uint8_t *p; uint32_t span, stride, forma, off, chk, estable, cambios; uint64_t hash; uint8_t dinamico; } ReEnt;
static ReEnt g_re[RE_ENT];
static uint8_t *g_re_mem;
static uint32_t g_re_off, g_re_gen_llena;
static int g_re_llena;
static unsigned long g_re_si, g_re_no, g_re_din;
static int re_activo(void) {
    static int on = -1;
    if (on < 0) {
        const char *e = getenv("PB_SIN_REEMPAQUE");
        on = !(e && *e == '1') && (g_re_mem = (uint8_t *)malloc(RE_SIZE)) != NULL;
        printf("[reempaque] vértices reempaquetados: %s\n", on ? "sí" : "no");
    }
    return on;
}
static uint64_t re_hash(const uint8_t *p, size_t n) {
    uint64_t h = 0x9E3779B97F4A7C15ull ^ n;
    size_t i = 0;
    for (; i + 8 <= n; i += 8) { uint64_t w; memcpy(&w, p + i, 8); h = (h ^ w) * 0x9E3779B97F4A7C15ull; h ^= h >> 29; }
    for (; i < n; i++) h = (h ^ p[i]) * 0x100000001B3ull;
    return h ^ (h >> 32);
}
/* w = 1.0 en cada formato GXM (lo que ponía el camino viejo en el componente que falta) */
static void re_uno(uint8_t fmt, uint8_t *d) {
    static const uint16_t u[9] = { 1, 1, 1, 1, 255, 127, 65535, 32767, 0x3C00 };
    if (fmt == 9) { float f = 1.0f; memcpy(d, &f, 4); }
    else if (comp_size(fmt) == 1) d[0] = (uint8_t)u[fmt];
    else memcpy(d, &u[fmt], 2);
}
/* A qué se pasa un atributo: *df/*dc formato y componentes de destino. 0 copia, 1 copia con w = 1, 2 a F16, 3 a F32. */
static int re_destino(uint8_t fmt, int comps, uint8_t *df, uint8_t *dc) {
    *df = fmt; *dc = (uint8_t)comps;
    if (gpu_vfmt_ok(fmt, (uint8_t)comps)) return 0;
    if (comps == 3 && gpu_vfmt_ok(fmt, 4)) { *dc = 4; return 1; }
    if (fmt <= 1) { *df = 8; *dc = comps <= 2 ? 2 : 4; return 2; }
    *df = 9;
    return 3;
}
static uint16_t re_h16(int v) {   /* entero de -128..255 a F16, exacto */
    uint32_t s = v < 0 ? 0x8000u : 0u, a = (uint32_t)(v < 0 ? -v : v), e = 0;
    if (!a) return 0;
    while (a >> (e + 1)) e++;
    return (uint16_t)(s | (e + 15u) << 10 | ((a << (10u - e)) & 0x3FFu));
}
/* [p, p + span*stride) (los últimos need bytes del último registro) con la forma fo; NULL: camino viejo. */
static const uint8_t *re_busca(const uint8_t *p, uint32_t span, uint32_t stride, uint32_t need, const ReForma *fo) {
    extern unsigned port_display_frames(void);
    if (g_re_llena) {   /* llena: se empieza de cero cuando la caché de vértices ya se vació (las direcciones se repiten) */
        if (gpu_vc_gen() == g_re_gen_llena) return NULL;
        memset(g_re, 0, sizeof(g_re)); g_re_off = 0; g_re_llena = 0;
    }
    uint32_t fr = port_display_frames(), forma = (uint32_t)re_hash((const uint8_t *)fo, sizeof(*fo));
    size_t nb = (size_t)(span - 1) * stride + need;
    { static unsigned long nn; if (++nn % 60000 == 0) printf("[reempaque] aciertos %lu, conversiones %lu, dinamicos %lu, usado %u KB\n", g_re_si, g_re_no, g_re_din, g_re_off >> 10); }
    uint32_t h = (uint32_t)(((uintptr_t)p ^ (uint64_t)span * 2654435761u ^ forma) * 0x9E3779B97F4A7C15ull >> 40) & (RE_ENT - 1);
    ReEnt *e = NULL, *libre = NULL;
    for (uint32_t k = 0; k < 8; k++) {
        ReEnt *c = &g_re[(h + k) & (RE_ENT - 1)];
        if (c->p == p && c->span == span && c->stride == stride && c->forma == forma) { e = c; break; }
        if (!c->p && !libre) libre = c;
    }
    uint64_t x;
    if (e) {
        if (e->dinamico) { g_re_din++; return NULL; }
        if (e->estable >= 8 && fr - e->chk < 8) { g_re_si++; return g_re_mem + e->off; }
        x = re_hash(p, nb);
        e->chk = fr;
        if (x == e->hash) { e->estable++; g_re_si++; return g_re_mem + e->off; }
        e->estable = 0;
        if (++e->cambios >= 3) { e->dinamico = 1; g_re_din++; return NULL; }
    } else {
        e = libre ? libre : &g_re[h];
        memset(e, 0, sizeof(*e));
        x = re_hash(p, nb);
    }
    uint32_t off = (g_re_off + 15u) & ~15u;
    size_t tam = (size_t)span * fo->stride;
    if (off + tam > RE_SIZE) { e->p = NULL; g_re_llena = 1; g_re_gen_llena = gpu_vc_gen(); gpu_vc_pide_vaciar(); return NULL; }
    uint8_t *dst = g_re_mem + off;
    memset(dst, 0, tam);
    for (uint32_t k = 0; k < fo->n; k++) {
        uint32_t cs = comp_size(fo->a[k].fmt), comps = fo->a[k].comps & 15u, m = cs * comps;
        int modo = fo->a[k].comps >> 4;
        for (uint32_t i = 0; i < span; i++) {
            uint8_t *d = dst + (size_t)i * fo->stride + fo->a[k].off;
            const uint8_t *o = p + (size_t)i * stride + fo->a[k].src;
            if (modo <= 1) {
                memcpy(d, o, m);
                if (modo) re_uno(fo->a[k].fmt, d + m);
            } else if (modo == 2) {   /* lo que falta: y, z = 0 y w = 1, como el camino viejo */
                uint16_t h[4] = { 0, 0, 0, 0x3C00 };
                for (uint32_t q = 0; q < comps; q++) h[q] = re_h16(fo->a[k].fmt ? (int)(int8_t)o[q] : (int)o[q]);
                memcpy(d, h, comps <= 2 ? 4u : 8u);
            } else for (uint32_t q = 0; q < comps; q++) { float x = read_comp(o, fo->a[k].fmt, (int)q); memcpy(d + 4 * q, &x, 4); }
        }
    }
    e->p = p; e->span = span; e->stride = stride; e->forma = forma; e->off = off; e->chk = fr; e->hash = x;
    g_re_off = off + (uint32_t)tam; g_re_no++;
    return dst;
}
#endif
/* Devuelve 1 (vértices en el orden de g_vsrc), 2 (rango seguido""", 'funciones')
    x54 = r54(x54, "    for (int i = 0; i < 16; i++) smap[i] = -1;\n    for (uint32_t k = 0; k < vi->nattr; k++) {\n        const V3kAttr *va = &vi->attr[k];\n        if (va->semantic || va->loc >= nloc) continue;\n        const Attr *a = NULL;\n        for (int q = 0; q < v->nattr; q++) if (v->attr[q].reg == va->reg) { a = &v->attr[q]; break; }\n        if (!a || a->stream >= 16 || !streams[a->stream]) continue;\n        if (va->regformat) { g_crudo_por[1]++; return 0; }",
"    uint32_t pb_re = 0;   /* p54: bindings que hay que reempaquetar */\n    for (int i = 0; i < 16; i++) smap[i] = -1;\n    for (uint32_t k = 0; k < vi->nattr; k++) {\n        const V3kAttr *va = &vi->attr[k];\n        if (va->semantic || va->loc >= nloc) continue;\n        const Attr *a = NULL;\n        for (int q = 0; q < v->nattr; q++) if (v->attr[q].reg == va->reg) { a = &v->attr[q]; break; }\n        if (!a || a->stream >= 16 || !streams[a->stream]) continue;\n        if (va->regformat) { g_crudo_por[1]++; return 0; }", 'bucle')
    x54 = r54(x54, "        if (comps < 1 || comps > 4 || a->format > 9 || !gpu_vfmt_ok(a->format, (uint8_t)comps)) { g_crudo_por[2]++; return 0; }\n        uint32_t stride = v->stride[a->stream], cs = comp_size(a->format);\n        if (a->offset % cs || stride % cs || stride > 2048 || a->offset > 2047) { g_crudo_por[3]++; return 0; }\n",
"""        int pb_malo = 0;
#ifdef __ANDROID__   /* p54: formato no admitido (3 componentes) o registro desalineado: se reempaqueta el flujo */
        if (comps >= 1 && comps <= 4 && a->format <= 9 && re_activo()) {
            uint8_t df, dc;
            uint32_t st = v->stride[a->stream], c1 = comp_size(a->format);
            pb_malo = (re_destino(a->format, comps, &df, &dc) || a->offset % c1 || st % c1) && gpu_vfmt_ok(df, dc) &&
                      st && st <= 2048 && a->offset <= 2047 && !(v->index_source[a->stream] & 2);
        }
#endif
        if (!pb_malo && (comps < 1 || comps > 4 || a->format > 9 || !gpu_vfmt_ok(a->format, (uint8_t)comps))) { g_crudo_por[2]++; return 0; }
        uint32_t stride = v->stride[a->stream], cs = comp_size(a->format);
        if (!pb_malo && (a->offset % cs || stride % cs || stride > 2048 || a->offset > 2047)) { g_crudo_por[3]++; return 0; }
""", 'motivos')
    x54 = r54(x54, "        uint32_t end = a->offset + cs * (uint32_t)comps;\n        if (end > need[b]) need[b] = end;\n",
"        if (pb_malo) pb_re |= 1u << b;\n        uint32_t end = a->offset + cs * (uint32_t)comps;\n        if (end > need[b]) need[b] = end;\n", 'marca')
    x54 = r54(x54, "    *lo_out = lo;\n    for (uint32_t b = 0; b < lay->nbind; b++) {\n", """    *lo_out = lo;
#ifdef __ANDROID__   /* p54 */
    const uint8_t *pb_dat[GPU_VLAY_MAXB] = { 0 };
    if (pb_re) {
        if (!rango) { g_crudo_por[9]++; return 0; }
        for (uint32_t b = 0; b < lay->nbind; b++) {
            if (!(pb_re >> b & 1)) continue;
            uint32_t st = lay->stride[b], o = 0;
            if (st < need[b]) { g_crudo_por[6]++; return 0; }
            const uint8_t *base = (const uint8_t *)vita_mem_ptr(streams[bstream[b]], maxsrc * st + need[b]);
            if (!base) { g_crudo_por[8]++; return 0; }
            ReForma fo; memset(&fo, 0, sizeof(fo));
            for (uint32_t l = 0; l < nloc && l < 16; l++) {
                if (lay->loc_bind[l] != b) continue;
                uint8_t fm = lay->loc_fmt[l] >> 4, cc = lay->loc_fmt[l] & 15, df, dc;
                int modo = re_destino(fm, cc, &df, &dc);
                fo.a[fo.n].fmt = fm; fo.a[fo.n].comps = (uint8_t)(cc | modo << 4);
                fo.a[fo.n].src = lay->loc_off[l]; fo.a[fo.n].off = (uint8_t)o; fo.n++;
                lay->loc_off[l] = (uint16_t)o; lay->loc_fmt[l] = (uint8_t)(df << 4 | dc);
                o += (comp_size(df) * (uint32_t)dc + 3u) & ~3u;
            }
            if (!fo.n || o > 252) { g_crudo_por[10]++; return 0; }
            fo.stride = (uint8_t)o;
            pb_dat[b] = re_busca(base + (size_t)lo * st, span, st, need[b], &fo);
            if (!pb_dat[b]) { g_crudo_por[11]++; return 0; }
            lay->stride[b] = (uint16_t)o; need[b] = o;
        }
    }
#endif
    for (uint32_t b = 0; b < lay->nbind; b++) {
#ifdef __ANDROID__
        if (pb_dat[b]) { bdata[b] = pb_dat[b]; bbytes[b] = span * lay->stride[b]; continue; }
#endif
""", 'datos')
    if ok54:
        open(fg53, 'w', encoding='utf-8').write(g54); open(fx53, 'w', encoding='utf-8').write(x54); cambios += 1

# 55. Hilo GPU más ligero (2026-12-16, plan de optimización). Perfil del hilo: ~8 % en la huella byte a byte de los 16
#     descriptores de texturas (384 bytes por dibujo), más pedir y escribir conjuntos nuevos en cada escena y copias desde
#     una cola de 48 MB que da la vuelta entera (datos siempre fuera de la caché del procesador).
#     - Conjuntos de 16 texturas permanentes entre escenas (pool propio). Solo dependen de vistas y samplers: cuando se
#       destruye una vista (dead_flush) o se llena, se dejan de usar y se vacían al empezar la escena siguiente con todo
#       parado. `PB_SIN_SETS_FIJOS=1` los quita.
#     - Huellas de 8 en 8 bytes.
#     - Con la cola vacía se vuelve al principio. `PB_COLA_SIN_REINICIO=1` lo quita.
def r55(s, a, b, nombre):
    global ok55
    if s.count(a) != 1:
        print(f'AVISO: parche 55 no aplicado ({nombre}: {s.count(a)} coincidencias)'); ok55 = False; return s
    return s.replace(a, b, 1)
g55 = open(fg53, encoding='utf-8').read()
if 'PB_SIN_SETS_FIJOS' not in g55:
    ok55 = True
    g55 = r55(g55, "static uint16_t vlay_id(const GpuVLayout *l) {\n    uint32_t h = 2166136261u;\n    const uint8_t *p = (const uint8_t *)l;\n    for (size_t i = 0; i < sizeof(*l); i++) h = (h ^ p[i]) * 16777619u;\n",
r"""/* ANDROID p55: huella de 8 en 8 bytes */
static uint64_t pb_h64(const void *q, size_t n) {
    const uint8_t *p = (const uint8_t *)q;
    uint64_t h = 0x9E3779B97F4A7C15ull ^ n;
    size_t i = 0;
    for (; i + 8 <= n; i += 8) { uint64_t w; memcpy(&w, p + i, 8); h = (h ^ w) * 0x9E3779B97F4A7C15ull; h ^= h >> 32; }
    if (i < n) { uint64_t w = 0; memcpy(&w, p + i, n - i); h = (h ^ w) * 0x9E3779B97F4A7C15ull; h ^= h >> 32; }
    return h;
}
static int g_tsp_sucio;   /* p55: conjuntos permanentes por vaciar (se destruyó una vista o se llenó) */
static uint16_t vlay_id(const GpuVLayout *l) {
    uint32_t h = (uint32_t)pb_h64(l, sizeof(*l));
""", 'vlay')
    g55 = r55(g55, "    const uint8_t *p = (const uint8_t *)k;\n    uint32_t h = 2166136261u;\n    for (size_t i = 0; i < sizeof(*k); i++) h = (h ^ p[i]) * 16777619u;\n    return h;\n",
                   "    return (uint32_t)pb_h64(k, sizeof(*k));   /* p55 */\n", 'pipe_hash')
    g55 = r55(g55, "static void dead_flush(void) {\n", "static void dead_flush(void) {\n    if (g_ndead) g_tsp_sucio = 1;   /* p55 */\n", 'dead')
    g55 = r55(g55, "            uint32_t hh = 2166136261u;\n            const uint8_t *b = (const uint8_t *)tex[u];\n            for (size_t k = 0; k < sizeof(GpuTexture); k++) hh = (hh ^ b[k]) * 16777619u;\n",
                   "            uint32_t hh = (uint32_t)pb_h64(tex[u], sizeof(GpuTexture));   /* p55 */\n", 'memo')
    g55 = r55(g55, "static VkDescriptorSet texset_busca(const VkDescriptorImageInfo ii[16], uint32_t *hp, uint32_t *slot) {\n    uint32_t h = 2166136261u;\n    const uint8_t *b = (const uint8_t *)ii;\n    for (size_t i = 0; i < sizeof(VkDescriptorImageInfo) * 16; i++) h = (h ^ b[i]) * 16777619u;\n",
r"""/* p55: conjuntos permanentes entre escenas (solo el hilo que graba los toca). */
#define TSP_N   16384
#define TSP_MAX 8192
static struct { uint64_t h; uint32_t i; } g_tsp[TSP_N];   /* i = 1 + posición en g_tsp_d */
static struct { VkDescriptorImageInfo ii[16]; VkDescriptorSet set; } *g_tsp_d;
static VkDescriptorPool g_tsp_pool;
static uint32_t g_tsp_n;
unsigned long g_tsp_si, g_tsp_no, g_tsp_vac;
/* Antes de grabar la escena (aún sin dibujos): con algo sucio, esperar las escenas en vuelo y empezar de cero. */
static void tsp_inicio_escena(void) {
    if (!g_tsp_sucio) return;
    if (g_tsp_pool && g_tsp_n) {
        ctx_complete_all();
        vkResetDescriptorPool(g_dev, g_tsp_pool, 0);
        memset(g_tsp, 0, sizeof(g_tsp)); g_tsp_n = 0; g_tsp_vac++;
    }
    g_tsp_sucio = 0;
}
static VkDescriptorSet tsp_busca(const VkDescriptorImageInfo ii[16]) {
    static int on = -1;
    if (on < 0) {
        const char *e = getenv("PB_SIN_SETS_FIJOS");
        on = !(e && *e == '1');
        if (on) {
            VkDescriptorPoolSize ps = { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, TSP_MAX * 16 };
            VkDescriptorPoolCreateInfo dp = { VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO };
            dp.maxSets = TSP_MAX; dp.poolSizeCount = 1; dp.pPoolSizes = &ps;
            g_tsp_d = calloc(TSP_MAX, sizeof(*g_tsp_d));
            if (!g_tsp_d || vkCreateDescriptorPool(g_dev, &dp, NULL, &g_tsp_pool) != VK_SUCCESS) { g_tsp_pool = VK_NULL_HANDLE; on = 0; }
        }
        printf("[sets] conjuntos de texturas permanentes: %s\n", on ? "sí" : "no");
    }
    if (!on || g_tsp_sucio) return VK_NULL_HANDLE;
    { static unsigned long nn; if (++nn % 60000 == 0) printf("[sets] reutilizados %lu, nuevos %lu, vaciados %lu, en uso %u\n", g_tsp_si, g_tsp_no, g_tsp_vac, g_tsp_n); }
    uint64_t h = pb_h64(ii, sizeof(VkDescriptorImageInfo) * 16);
    uint32_t s = (uint32_t)h & (TSP_N - 1);
    for (; g_tsp[s].i; s = (s + 1) & (TSP_N - 1))   /* como mucho la mitad llena: siempre hay hueco */
        if (g_tsp[s].h == h && !memcmp(g_tsp_d[g_tsp[s].i - 1].ii, ii, sizeof(g_tsp_d[0].ii))) { g_tsp_si++; return g_tsp_d[g_tsp[s].i - 1].set; }
    if (g_tsp_n >= TSP_MAX) { g_tsp_sucio = 1; return VK_NULL_HANDLE; }
    VkDescriptorSetAllocateInfo ai = { VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO };
    ai.descriptorPool = g_tsp_pool; ai.descriptorSetCount = 1; ai.pSetLayouts = &g_dsl_tex_all;
    VkDescriptorSet set;
    if (vkAllocateDescriptorSets(g_dev, &ai, &set) != VK_SUCCESS) { g_tsp_sucio = 1; return VK_NULL_HANDLE; }
    VkWriteDescriptorSet w = { VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET };
    w.dstSet = set; w.descriptorCount = 16; w.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER; w.pImageInfo = ii;
    vkUpdateDescriptorSets(g_dev, 1, &w, 0, NULL);
    memcpy(g_tsp_d[g_tsp_n].ii, ii, sizeof(g_tsp_d[0].ii)); g_tsp_d[g_tsp_n].set = set;
    g_tsp[s].h = h; g_tsp[s].i = ++g_tsp_n; g_tsp_no++;
    return set;
}
static VkDescriptorSet texset_busca(const VkDescriptorImageInfo ii[16], uint32_t *hp, uint32_t *slot) {
    uint32_t h = (uint32_t)pb_h64(ii, sizeof(VkDescriptorImageInfo) * 16);   /* p55 */
""", 'texset')
    g55 = r55(g55, "    sets[1] = igual ? prev_set : sin_cache ? VK_NULL_HANDLE : texset_busca(ii, &th, &tslot);\n",
"""    sets[1] = igual ? prev_set : sin_cache ? VK_NULL_HANDLE : tsp_busca(ii);   /* p55: permanente; si no, el de la escena */
    if (!sets[1] && !sin_cache) sets[1] = texset_busca(ii, &th, &tslot);
""", 'uso')
    g55 = r55(g55, "    if (g_ndead) { g_mot = 3; ctx_complete_all(); dead_flush(); }   /* imágenes viejas: que ninguna escena en vuelo las use */\n",
"""    if (g_ndead) { g_mot = 3; ctx_complete_all(); dead_flush(); }   /* imágenes viejas: que ninguna escena en vuelo las use */
    tsp_inicio_escena();   /* p55 */
""", 'escena')
    g55 = r55(g55, "static void vc_inicio_escena(void);\n", "static void vc_inicio_escena(void);\nstatic void tsp_inicio_escena(void);   /* p55 */\n", 'decl')
    g55 = r55(g55, "    for (;;) {\n        size_t h = g_cq_head, t = g_cq_tail;\n        if (h >= t) {\n",
"""    static int reinicia = -1;   /* p55: vacía (y el hilo GPU sin nada a medias): volver al principio, que está en caché */
    if (reinicia < 0) { const char *e = getenv("PB_COLA_SIN_REINICIO"); reinicia = !(e && *e == '1'); }
    if (reinicia && g_cq_head == g_cq_tail) g_cq_head = g_cq_tail = 0;
    for (;;) {
        size_t h = g_cq_head, t = g_cq_tail;
        if (h >= t) {
""", 'cola')
    if ok55:
        open(fg53, 'w', encoding='utf-8').write(g55); cambios += 1

# 56. Dibujos seguidos con el mismo estado (2026-12-16; idea del proyecto mlb-15-recomp de PS3, que junta los dibujos
#     seguidos). Medido: el 23-24 % de los dibujos repite estado, texturas, uniformes y flujos del anterior y solo cambia el
#     trozo de índices. En vez del registro entero se encola uno corto (CQ_REPITE) y el hilo GPU solo enlaza vértices y
#     dibuja. Se compara con el último registro de la cola, que sigue intacto mientras no se vuelva al principio.
#     Necesita índices y vértices en caché (p21, p53). `PB_SIN_REPITE=1` lo quita.
def r56(s, a, b, nombre):
    global ok56
    if s.count(a) != 1:
        print(f'AVISO: parche 56 no aplicado ({nombre}: {s.count(a)} coincidencias)'); ok56 = False; return s
    return s.replace(a, b, 1)
g56 = open(fg53, encoding='utf-8').read()
if 'CQ_REPITE' not in g56:
    ok56 = True
    g56 = r56(g56, "CQ_PRESENT = 7, CQ_WANTRAW = 8 };", "CQ_PRESENT = 7, CQ_WANTRAW = 8, CQ_REPITE = 9 };", 'enum')
    g56 = r56(g56, "static uint8_t *g_cq;\n", """typedef struct {   /* p56: el dibujo anterior con otros índices */
    uint32_t tipo, bytes, ni, ninst, nbind, ic_off, ic_t16; int32_t ic_vtx;
    VkBuffer pbuf[GPU_VLAY_MAXB];
    VkDeviceSize poff[GPU_VLAY_MAXB];
    uint32_t bbytes[GPU_VLAY_MAXB], o_vb[GPU_VLAY_MAXB];   /* vértices que no están en la caché: detrás del registro */
} CqRepite;
static const CqDraw *g_cq_ult;   /* último registro CQ_CRUDO si nada se ha encolado detrás salvo repeticiones (hilo de dibujo) */
unsigned long g_rep_si, g_rep_no, g_rep_mal, g_rep_por[4];
static uint8_t *g_cq;
""", 'tipos')
    g56 = r56(g56, "static int g_ib_otro;   /*", "static int g_rep_ok;    /* p56: el último dibujo crudo se grabó entero (hilo GPU) */\nstatic int g_ib_otro;   /*", 'rep_ok')
    g56 = r56(g56, "    g_vb_off = voff + vbytes;\n    g_ib_off += ibytes;\n    if (g_vb_off > g_vb_max)", "#ifdef __ANDROID__\n    g_rep_ok = lay != NULL;   /* p56 */\n#endif\n    g_vb_off = voff + vbytes;\n    g_ib_off += ibytes;\n    if (g_vb_off > g_vb_max)", 'ok fin')
    g56 = r56(g56, "static void *cq_hilo(void *x) {\n", r"""static void cq_repite(const CqRepite *q) {
    if (!g_rep_ok || !g_ok || !g_cur) { g_rep_mal++; return; }   /* el anterior no se dibujó: este tampoco podría */
    VkBuffer bb[GPU_VLAY_MAXB]; VkDeviceSize bo[GPU_VLAY_MAXB];
    uint32_t o = (g_vb_off + 15u) & ~15u;
    for (uint32_t b = 0; b < q->nbind; b++) {
        bb[b] = q->pbuf[b]; bo[b] = q->poff[b];
        if (bb[b]) continue;
        if (o + q->bbytes[b] > VB_SIZE) { g_drop_lleno++; g_drop_vb++; return; }
        memcpy((uint8_t *)g_vb.ptr + o, (const uint8_t *)q + q->o_vb[b], q->bbytes[b]);
        bb[b] = g_vb.buf; bo[b] = o; o += (q->bbytes[b] + 15u) & ~15u;
        g_vb_off = o;
    }
    if (g_vb_off > g_vb_max) g_vb_max = g_vb_off;
    vkCmdBindVertexBuffers(g_cmd, 0, q->nbind, bb, bo);
    int quiere = q->ic_t16 ? 1 : 2;
    if (g_ib_otro != quiere) {
        vkCmdBindIndexBuffer(g_cmd, g_icb.buf, 0, q->ic_t16 ? VK_INDEX_TYPE_UINT16 : VK_INDEX_TYPE_UINT32);
        g_ib_otro = quiere;
    }
    vkCmdDrawIndexed(g_cmd, q->ni, q->ninst, q->ic_off / (q->ic_t16 ? 2u : 4u), q->ic_vtx, 0);
    g_stat_draws++;
    g_cur->ndraws++;
}
static void *cq_hilo(void *x) {
""", 'ejecuta')
    g56 = r56(g56, "        if (r->tipo == CQ_CRUDO || r->tipo == CQ_V3K) cq_ejecuta(r);\n", """        if (r->tipo == CQ_REPITE) cq_repite((const CqRepite *)r);
        else if (r->tipo != CQ_SALTO) g_rep_ok = 0;
        if (r->tipo == CQ_REPITE) {}
        else if (r->tipo == CQ_CRUDO || r->tipo == CQ_V3K) cq_ejecuta(r);
""", 'despacho')
    g56 = r56(g56, "static void cq_vacia(void) {\n", "static void cq_vacia(void) {\n    if (!g_pb_soy_gpu) g_cq_ult = NULL;   /* p56 */\n", 'vacia')
    g56 = r56(g56, "    if (reinicia && g_cq_head == g_cq_tail) g_cq_head = g_cq_tail = 0;\n", "    if (reinicia && g_cq_head == g_cq_tail) { g_cq_head = g_cq_tail = 0; g_cq_ult = NULL; }\n", 'reinicio')
    g56 = r56(g56, "tipo = CQ_SALTO; g_cq_head = 0;", "tipo = CQ_SALTO; g_cq_head = 0; g_cq_ult = NULL;", 'salto')
    g56 = r56(g56, "static void cq_publica(uint8_t *p, size_t R) {\n", "static void cq_publica(uint8_t *p, size_t R) {\n    if (*(const uint32_t *)p != CQ_REPITE) g_cq_ult = NULL;   /* p56 */\n", 'publica')
    g56 = r56(g56, "    size_t R;\n    uint8_t *p = cq_nuevo(CQ_CRUDO,", r"""    /* p56: ¿igual que el anterior menos los índices? */
    static int repite = -1;
    if (repite < 0) { const char *e = getenv("PB_SIN_REPITE"); repite = !(e && *e == '1'); printf("[repite] %s\n", repite ? "sí" : "no"); }
    { static unsigned long nn; if (++nn % 150000 == 0) printf("[repite] cortos %lu, enteros %lu (sin indices en cache %lu, primero %lu, otro estado %lu, otros datos %lu), perdidos %lu\n", g_rep_si, g_rep_no, g_rep_por[0], g_rep_por[1], g_rep_por[2], g_rep_por[3], g_rep_mal); }
    const CqDraw *u = g_cq_ult;
    int por = !ic ? 0 : !u ? 1 : 2;
    if (repite && u && ic && u->vsm == vsm && u->fsm == fsm && u->nloc == nloc && u->vinfo_bytes == vinfo_bytes &&
        u->finfo_bytes == finfo_bytes && u->vbytes_data == vbytes_data && u->fbytes_data == fbytes_data && vdata && fdata &&
        !memcmp(&u->d, d, sizeof(*d)) && !memcmp(&u->lay, lay, sizeof(*lay)) && !memcmp(u->viewport, viewport, sizeof(u->viewport))) {
        const uint8_t *ub = (const uint8_t *)u;
        por = 3;
        int igual = !memcmp(ub + u->o_vdata, vdata, vbytes_data) && !memcmp(ub + u->o_fdata, fdata, fbytes_data) &&
                    !memcmp(ub + u->o_vinfo, vinfo, vinfo_bytes) && !memcmp(ub + u->o_finfo, finfo, finfo_bytes);
        for (int k = 0; k < 16 && igual; k++) {
            int hay = tex && tex[k];
            if (hay != (int)(u->texmask >> k & 1) || (hay && memcmp(&u->tex[k], tex[k], sizeof(GpuTexture)))) igual = 0;
        }
        if (igual) {
            size_t oq = CQ_AL(sizeof(CqRepite)), Rq = oq + extra;
            CqRepite *q = (CqRepite *)cq_reserva(Rq);
            q->tipo = CQ_REPITE; q->bytes = (uint32_t)Rq; q->ni = ni; q->ninst = ninst ? ninst : 1; q->nbind = lay->nbind;
            q->ic_off = g_ic_sel.off; q->ic_t16 = g_ic_sel.t16; q->ic_vtx = g_ic_sel.vtx;
            for (uint32_t b = 0; b < lay->nbind; b++) {
                q->pbuf[b] = pb[b]; q->poff[b] = po[b]; q->bbytes[b] = bbytes[b]; q->o_vb[b] = 0;
                if (!pb[b]) { q->o_vb[b] = (uint32_t)oq; memcpy((uint8_t *)q + oq, bdata[b], bbytes[b]); oq += CQ_AL(bbytes[b]); }
            }
            cq_publica((uint8_t *)q, Rq);
            g_rep_si++;
            return;
        }
    }
    g_rep_no++; g_rep_por[por]++;
    size_t R;
    uint8_t *p = cq_nuevo(CQ_CRUDO,""", 'crudo')
    g56 = r56(g56, "o += CQ_AL(bbytes[b]); }\n    }\n    cq_publica(p, R);\n", "o += CQ_AL(bbytes[b]); }\n    }\n    cq_publica(p, R);\n    g_cq_ult = (const CqDraw *)p;   /* p56 */\n", 'ult')
    if ok56:
        open(fg53, 'w', encoding='utf-8').write(g56); cambios += 1

# 57. Las cachés de geometría se comprueban una vez por fotograma (2026-12-17). Con la regla anterior (estable tras 8
#     comprobaciones iguales y después solo cada 8 fotogramas) un partido de 90 s dio 62 dibujos con índices viejos y 37 con
#     vértices viejos: triángulos estirados y recuadros durante unos fotogramas. Ahora solo se ahorra la comprobación
#     cuando el mismo trozo ya se comprobó en este fotograma (varios pases lo dibujan).
c57 = 0
for f57, viejo, nuevo in ((fg53, "e->gen == g_vc_gen && e->estable >= 8 && fr - e->chk < 8)", "e->gen == g_vc_gen && fr == e->chk)   /* p57 */"),
                          (fg53, "e->gen == g_ic_gen && e->estable >= 8 && fr - e->chk < 8)", "e->gen == g_ic_gen && fr == e->chk)   /* p57 */"),
                          (os.path.join(raiz, 'host', 'gxm.c'), "if (e->estable >= 8 && fr - e->chk < 8) { g_re_si++;", "if (fr == e->chk) { g_re_si++;   /* p57 */")):
    s57 = open(f57, encoding='utf-8').read()
    if viejo in s57:
        open(f57, 'w', encoding='utf-8').write(s57.replace(viejo, nuevo, 1)); c57 += 1
    elif '/* p57 */' not in s57:
        print('AVISO: parche 57 no aplicado en', os.path.basename(f57))
cambios += c57

# 58. Menos trabajo de GPU al terminar el fotograma (2026-12-22), para pasar de 30 FPS con la GPU a 285 MHz.
#     a) El escalado se dibuja en la propia imagen de la ventana (antes: textura intermedia y copia entera), con el shader de
#        5 lecturas (android/shaders/pp_escala5.frag); sin FXAA su pase no se hace. PB_PP_DIRECTO=0 deja el camino anterior.
#     b) La segunda escena del fotograma sobre la misma superficie, si no dibuja nada, no se envía. PB_ESCENA_VACIA=1 la envía.
#     c) PB_GPU_TIEMPOS también mide el pase final. 
#     d) Profundidad D24S8 en vez de D32S8: mapa de sombras ~75 -> ~56 ms/s, misma imagen. PB_DS24=0 la deja como antes.
g58 = open(fg53, encoding='utf-8').read()
if '/* p58' not in g58:
    ok58 = True
    def r58(s, a, b, nombre):
        global ok58
        if s.count(a) != 1:
            print(f'AVISO: parche 58 no aplicado ({nombre}: {s.count(a)} coincidencias)'); ok58 = False; return s
        return s.replace(a, b, 1)
    g58 = r58(g58, '#include "pp_escala_frag.h"\n', '#include "pp_escala_frag.h"\n#ifdef __ANDROID__\n#include "pp_escala5_frag.h"   /* p58 */\n#include "pp_fxaa_m_frag.h"\n#endif\n', 'include')
    g58 = r58(g58, 'VK_FORMAT_D16_UNORM_S8_UINT };\n', 'VK_FORMAT_D16_UNORM_S8_UINT };\n#ifdef __ANDROID__   /* p58 */\n    { const char *e = getenv("PB_DS24"); if (!(e && *e == \'0\')) { cand[0] = VK_FORMAT_D24_UNORM_S8_UINT; cand[1] = VK_FORMAT_D32_SFLOAT_S8_UINT; } }\n#endif\n', 'ds24')
    # tiempos del pase final
    g58 = r58(g58, 'qi.queryCount = 2 * NCTX;', 'qi.queryCount = 2 * NCTX + 2;', 'consultas')
    g58 = r58(g58, '#else\n#define pb_ts_inicio() ((void)0)\n', """static int pb_ts_pok;
static void pb_ts_pres(VkCommandBuffer cb, int fin) {   /* p58: pase final */
    if (!pb_ts_activo()) return;
    if (!fin) pb_ts_rst(cb, pb_ts_pool, 2u * NCTX, 2);
    pb_ts_wr(cb, fin ? VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT : VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, pb_ts_pool, 2u * NCTX + (fin ? 1u : 0u));
    if (fin) pb_ts_pok = 1;
}
static void pb_ts_pres_lee(void) {
    static double t0, ms; static unsigned n;
    if (pb_ts_on <= 0 || !pb_ts_pok) return;
    pb_ts_pok = 0;
    uint64_t v[2];
    if (pb_ts_get(g_dev, pb_ts_pool, 2u * NCTX, 2, sizeof(v), v, 8, VK_QUERY_RESULT_64_BIT) != VK_SUCCESS || v[1] < v[0]) return;
    ms += (double)(v[1] - v[0]) * pb_ts_ns / 1e6; n++;
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    double t = ts.tv_sec + ts.tv_nsec * 1e-9;
    if (t0 == 0) t0 = t;
    if (t - t0 >= 5.0) { printf("[gputiempo-final] pase final %.0f/s %.1f ms/s (%.2f ms cada uno)\\n", n / (t - t0), ms / (t - t0), ms / n); t0 = t; ms = 0; n = 0; }
}
#else
#define pb_ts_pres(cb, fin) ((void)0)
#define pb_ts_pres_lee() ((void)0)
#define pb_ts_inicio() ((void)0)
""", 'tiempos')
    # escalado directo a la ventana
    g58 = r58(g58, 'static int pp_prepare(VkImageView src,', """#ifdef __ANDROID__   /* p58: escalado directo a la imagen de la ventana */
static VkRenderPass g_ppd_pass; static VkPipeline g_ppd_pipe, g_ppd_fxaa; static VkFormat g_ppd_fmt;
static VkImageView g_ppd_view[8]; static VkFramebuffer g_ppd_fb[8];
static uint32_t g_ppd_sw, g_ppd_sh; static int g_ppd_mal;
static void ppd_libera(void) {   /* antes de destruir la swapchain (con la GPU parada) */
    for (int i = 0; i < 8; i++) {
        if (g_ppd_fb[i]) { vkDestroyFramebuffer(g_dev, g_ppd_fb[i], NULL); g_ppd_fb[i] = VK_NULL_HANDLE; }
        if (g_ppd_view[i]) { vkDestroyImageView(g_dev, g_ppd_view[i], NULL); g_ppd_view[i] = VK_NULL_HANDLE; }
    }
}
static int ppd_crea(uint32_t idx) {
    if (!g_ppd_pass) {
        VkAttachmentDescription att = { 0 };
        att.format = g_ppd_fmt; att.samples = VK_SAMPLE_COUNT_1_BIT;
        att.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR; att.storeOp = VK_ATTACHMENT_STORE_OP_STORE;   /* franjas negras */
        att.stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE; att.stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
        att.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED; att.finalLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;   /* para el rótulo */
        VkAttachmentReference ref = { 0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
        VkSubpassDescription sub = { 0 };
        sub.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS; sub.colorAttachmentCount = 1; sub.pColorAttachments = &ref;
        VkSubpassDependency dep[2]; memset(dep, 0, sizeof(dep));
        dep[0].srcSubpass = VK_SUBPASS_EXTERNAL; dep[0].srcStageMask = dep[0].dstStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
        dep[0].dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
        dep[1].dstSubpass = VK_SUBPASS_EXTERNAL; dep[1].srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
        dep[1].dstStageMask = VK_PIPELINE_STAGE_TRANSFER_BIT; dep[1].srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
        dep[1].dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        VkRenderPassCreateInfo rpi = { VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO };
        rpi.attachmentCount = 1; rpi.pAttachments = &att; rpi.subpassCount = 1; rpi.pSubpasses = &sub;
        rpi.dependencyCount = 2; rpi.pDependencies = dep;
        if (vkCreateRenderPass(g_dev, &rpi, NULL, &g_ppd_pass) != VK_SUCCESS) { g_ppd_pass = VK_NULL_HANDLE; return 0; }
        VkShaderModule vs, fs;
        VkShaderModuleCreateInfo smi = { VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO };
        smi.codeSize = sizeof(spv_pp_vert); smi.pCode = spv_pp_vert;
        if (vkCreateShaderModule(g_dev, &smi, NULL, &vs) != VK_SUCCESS) return 0;
        smi.codeSize = sizeof(spv_pp_escala5_frag); smi.pCode = spv_pp_escala5_frag;
        if (vkCreateShaderModule(g_dev, &smi, NULL, &fs) != VK_SUCCESS) return 0;
        VkRenderPass antes = g_pp_pass; g_pp_pass = g_ppd_pass;
        int ok = pp_pipeline(vs, fs, &g_ppd_pipe);
        g_pp_pass = antes;
        if (!ok) { g_ppd_pipe = VK_NULL_HANDLE; return 0; }
        smi.codeSize = sizeof(spv_pp_fxaa_m_frag); smi.pCode = spv_pp_fxaa_m_frag;
        if (vkCreateShaderModule(g_dev, &smi, NULL, &fs) != VK_SUCCESS || !pp_pipeline(vs, fs, &g_ppd_fxaa)) g_ppd_fxaa = g_pp_pipe_fxaa;
    }
    if (!g_ppd_pipe) return 0;
    if (!g_ppd_fb[idx]) {
        VkImageViewCreateInfo vi = { VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO };
        vi.image = g_swap_img[idx]; vi.viewType = VK_IMAGE_VIEW_TYPE_2D; vi.format = g_ppd_fmt;
        vi.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT; vi.subresourceRange.levelCount = 1; vi.subresourceRange.layerCount = 1;
        if (!g_ppd_view[idx] && vkCreateImageView(g_dev, &vi, NULL, &g_ppd_view[idx]) != VK_SUCCESS) { g_ppd_view[idx] = VK_NULL_HANDLE; return 0; }
        VkFramebufferCreateInfo fi = { VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO };
        fi.renderPass = g_ppd_pass; fi.attachmentCount = 1; fi.pAttachments = &g_ppd_view[idx];
        fi.width = g_swap_ext.width; fi.height = g_swap_ext.height; fi.layers = 1;
        if (vkCreateFramebuffer(g_dev, &fi, NULL, &g_ppd_fb[idx]) != VK_SUCCESS) { g_ppd_fb[idx] = VK_NULL_HANDLE; return 0; }
    }
    return 1;
}
/* 1 = el pase final irá directo a la imagen idx de la ventana */
static int ppd_prepara(VkImageView src, uint32_t sw, uint32_t sh, uint32_t idx) {
    static int on = -1;
    if (on < 0) { const char *e = getenv("PB_PP_DIRECTO"); on = !(e && *e == '0'); printf("[gpu] escalado directo a la ventana: %s\\n", on ? "sí" : "no"); }
    if (!on || g_ppd_mal || idx >= 8 || !src || !pp_on()) return 0;
    if (!ppd_crea(idx)) { g_ppd_mal = 1; printf("[gpu] escalado directo: no disponible, camino anterior\\n"); return 0; }
    if (g_pp_fxaa != 0.0f && !pp_img(&g_pp_mid, sw, sh)) return 0;
    pp_bind(g_pp_set_src, src);
    if (g_pp_fxaa != 0.0f && g_pp_mid_bound != g_pp_mid.view) { pp_bind(g_pp_set_mid, g_pp_mid.view); g_pp_mid_bound = g_pp_mid.view; }
    g_ppd_sw = sw; g_ppd_sh = sh;
    return 1;
}
#endif
static int pp_prepare(VkImageView src,""", 'directo')
    g58 = r58(g58, '/* MLB15_VOLCAR_POST=n: cada n escenas de pantalla pasa el pase final y lo guarda (sin ventana). */', """#ifdef __ANDROID__   /* p58 */
static void ppd_record(VkCommandBuffer cb, uint32_t idx, int32_t x, int32_t y, uint32_t dw, uint32_t dh) {
    float sw = (float)g_ppd_sw, sh = (float)g_ppd_sh;
    float pc[8] = { 1.0f / sw, 1.0f / sh, sw, sh, g_pp_fxaa, g_pp_sharp, (float)dw / sw, 0 };
    { static int bic = -1; if (bic < 0) { const char *e = getenv("PB_BICUBICO"); bic = e && *e == '1'; }
      if (!bic && pc[6] > 1.0f && pc[6] < 1.5f) pc[6] = 1.0f; }
    VkDescriptorSet set = g_pp_set_src;
    if (g_pp_fxaa != 0.0f) { pp_pass(cb, &g_pp_mid, g_ppd_fxaa, g_pp_set_src, pc); set = g_pp_set_mid; }
    VkClearValue cv; memset(&cv, 0, sizeof(cv)); cv.color.float32[3] = 1.0f;
    VkRenderPassBeginInfo rb = { VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO };
    rb.renderPass = g_ppd_pass; rb.framebuffer = g_ppd_fb[idx]; rb.renderArea.extent = g_swap_ext;
    rb.clearValueCount = 1; rb.pClearValues = &cv;
    vkCmdBeginRenderPass(cb, &rb, VK_SUBPASS_CONTENTS_INLINE);
    vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, g_ppd_pipe);
    vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, g_pp_layout, 0, 1, &set, 0, NULL);
    VkViewport vp = { (float)x, (float)y, (float)dw, (float)dh, 0, 1 };
    int32_t x0 = x < 0 ? 0 : x, y0 = y < 0 ? 0 : y, x1 = x + (int32_t)dw, y1 = y + (int32_t)dh;
    if (x1 > (int32_t)g_swap_ext.width) x1 = (int32_t)g_swap_ext.width;
    if (y1 > (int32_t)g_swap_ext.height) y1 = (int32_t)g_swap_ext.height;
    VkRect2D sc = { { x0, y0 }, { (uint32_t)(x1 - x0), (uint32_t)(y1 - y0) } };
    vkCmdSetViewport(cb, 0, 1, &vp);
    vkCmdSetScissor(cb, 0, 1, &sc);
    vkCmdPushConstants(cb, g_pp_layout, VK_SHADER_STAGE_FRAGMENT_BIT, 0, 32, pc);
    vkCmdDraw(cb, 3, 1, 0, 0);
    vkCmdEndRenderPass(cb);
}
#endif
/* MLB15_VOLCAR_POST=n: cada n escenas de pantalla pasa el pase final y lo guarda (sin ventana). */""", 'grabar')
    g58 = r58(g58, '    if (g_swap) vkDestroySwapchainKHR(g_dev, g_swap, NULL);\n    g_swap = sw;\n', '#ifdef __ANDROID__\n    ppd_libera(); g_ppd_fmt = fmt.format;   /* p58 */\n#endif\n    if (g_swap) vkDestroySwapchainKHR(g_dev, g_swap, NULL);\n    g_swap = sw;\n', 'swapchain')
    g58 = r58(g58, '    if (g_swap) { vkDestroySwapchainKHR(g_dev, g_swap, NULL); g_swap = VK_NULL_HANDLE; }\n', '    ppd_libera();   /* p58 */\n    if (g_swap) { vkDestroySwapchainKHR(g_dev, g_swap, NULL); g_swap = VK_NULL_HANDLE; }\n', 'superficie')
    g58 = r58(g58, '    int post = dw && dh && pp_prepare(pview, pw, ph, dw, dh);\n', """    int directo = 0;
#ifdef __ANDROID__
    directo = dw && dh && ppd_prepara(pview, pw, ph, idx);   /* p58 */
    pb_ts_pres_lee();
#endif
    int post = directo || (dw && dh && pp_prepare(pview, pw, ph, dw, dh));
""", 'preparar')
    g58 = r58(g58, "    if (post) pp_record(cb);   /* g_pp_out: ya al tamaño de destino */\n    barrier(cb, g_swap_img[idx], VK_IMAGE_LAYOUT_UNDEFINED,", """#ifdef __ANDROID__   /* p58 */
    pb_ts_pres(cb, 0);
    if (directo) ppd_record(cb, idx, ox - rx, oy - ry, dw, dh);
#endif
    if (!directo) {
    if (post) pp_record(cb);   /* g_pp_out: ya al tamaño de destino */
    barrier(cb, g_swap_img[idx], VK_IMAGE_LAYOUT_UNDEFINED,""", 'pres1')
    g58 = r58(g58, "                VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT);\n    osd_record(cb, g_swap_img[idx]);\n", "                VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT);\n    }\n    osd_record(cb, g_swap_img[idx]);\n", 'pres2')
    g58 = r58(g58, "            VK_ACCESS_TRANSFER_WRITE_BIT, 0, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT);\n    vkEndCommandBuffer(cb);\n\n    VkPipelineStageFlags wait = VK_PIPELINE_STAGE_TRANSFER_BIT;\n", "            VK_ACCESS_TRANSFER_WRITE_BIT, 0, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT);\n    pb_ts_pres(cb, 1);\n    vkEndCommandBuffer(cb);\n\n    VkPipelineStageFlags wait = directo ? VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT : VK_PIPELINE_STAGE_TRANSFER_BIT;\n", 'pres3')
    # escena vacía repetida
    g58 = r58(g58, "static void cq_vacia(void) {\n", "static void beg_publica(void);   /* p58 */\nstatic void cq_vacia(void) {\n    beg_publica();\n", 'vacia1')
    g58 = r58(g58, "static uint8_t *cq_reserva(size_t R) {\n", "static uint8_t *cq_reserva(size_t R) {\n    beg_publica();   /* p58 */\n", 'vacia2')
    g58 = r58(g58, "void gpu_scene_depth(uint32_t a) {\n    if (cq_activo()", """/* p58: el comienzo de escena se guarda hasta que haya algo que enviar; si la escena termina sin nada y ya hubo otra con
 * dibujos en la misma superficie este fotograma (el marcador, cuando no toca), no se envía. */
static uint32_t g_beg_a[9], g_beg_vis[16][4]; static int g_beg_pend, g_beg_nvis; static pthread_t g_beg_th; static unsigned g_beg_fot, g_beg_quitadas;
static void beg_publica(void) {
    if (!g_beg_pend || !pthread_equal(g_beg_th, pthread_self())) return;
    g_beg_pend = 0;
    cq_simple(CQ_BEGIN, g_beg_a, 9);
}
void gpu_scene_depth(uint32_t a) {
    if (cq_activo()""", 'vacia3')
    g58 = r58(g58, "    cq_simple(CQ_BEGIN, a, 9);\n}\nvoid gpu_scene_end(void) {\n    if (cq_activo() && pb_async_activo()) { g_pb_en_escena = 0; cq_simple(CQ_END, NULL, 0); return; }\n", """    static int enviar = -1; if (enviar < 0) { const char *e = getenv("PB_ESCENA_VACIA"); enviar = e && *e == '1'; }
    memcpy(g_beg_a, a, sizeof(a)); g_beg_th = pthread_self(); g_beg_pend = 1;
    if (g_beg_fot != g_cq_pres_enc) { g_beg_fot = g_cq_pres_enc; g_beg_nvis = 0; }
    uint32_t clave[4] = { color_addr, width, height, gxm_format };
    int visto = 0;   /* superficies con dibujos en este fotograma */
    for (int i = 0; i < g_beg_nvis; i++) if (!memcmp(g_beg_vis[i], clave, sizeof(clave))) visto = 1;
    if (enviar || !visto) beg_publica();
}
void gpu_scene_end(void) {
    if (cq_activo() && pb_async_activo()) {
        g_pb_en_escena = 0;
        if (g_beg_pend) {   /* p58: vacía */
            g_beg_pend = 0;
            if (++g_beg_quitadas == 1 || g_beg_quitadas % 5000 == 0) printf("[escenas] vacías repetidas sin enviar: %u (%ux%u)\\n", g_beg_quitadas, g_beg_a[1], g_beg_a[2]);
            return;
        }
        if (g_beg_nvis < 16) { uint32_t *v = g_beg_vis[g_beg_nvis++]; v[0] = g_beg_a[0]; v[1] = g_beg_a[1]; v[2] = g_beg_a[2]; v[3] = g_beg_a[5]; }
        cq_simple(CQ_END, NULL, 0); return;
    }
""", 'vacia4')
    if ok58:
        open(fg53, 'w', encoding='utf-8').write(g58); cambios += 1

# 59. Panorámico real (2026-12-22). [video] panoramico=1 (PB_PANO): durante el partido la imagen llena la
#     pantalla enseñando más campo a los lados, sin estirar ni recortar. Tres piezas:
#     a) la proporción de la «Game Camera» del juego ([0x81E60CA8] -> +0x468 -> +0x20, de fábrica 16/9) pasa a la
#        de la ventana: con ella el juego calcula la proyección Y lo que se ve, así que no falta nada en los bordes;
#     b) la imagen del partido (720x408; los menús van a 960x544) se presenta a todo lo ancho; menús como siempre;
#     c) los dibujos del marcador (cámara fija «ElementRenderer»: x de 0 a 960 a distancia 480) se encogen a lo ancho hacia el centro, para que no
#        salgan estirados; los que ocupan todo el ancho (fundidos, franjas) se dejan.
#     El toque se sigue midiendo sobre el cuadro 16:9 del centro, que es donde queda el marcador.
def r59(ruta, pares):
    b = open(ruta, 'rb').read(); crlf = b'\r\n' in b; t = b.decode('utf-8').replace('\r\n', '\n')
    if 'ANDROID p59' in t: return 0
    for viejo, nuevo_ in pares:
        if t.count(viejo) != 1: print('p59: no encaja en', ruta, repr(viejo[:60])); return 0
        t = t.replace(viejo, nuevo_)
    open(ruta, 'wb').write((t.replace('\n', '\r\n') if crlf else t).encode('utf-8')); return 1
cambios += r59(os.path.join(raiz, 'host', 'gpu_vk.c'), [
('int gpu_ventana_a_panel(int mx, int my, int *px, int *py) {', """/* ANDROID p59: proporción de la ventana si el panorámico está puesto y la ventana es más ancha que 16:9; 0 = apagado */
static VkExtent2D g_swap_ext;
float pb_pano_proporcion(void) {
    static int on = -1;
    if (on < 0) { extern int launcher_ini_int(const char *, const char *, int); const char *e = getenv("PB_PANO"); on = e ? atoi(e) : launcher_ini_int("video", "panoramico", 0); }
    if (on <= 0 || !g_swap_ext.width || !g_swap_ext.height) return 0.0f;
    float a = (float)g_swap_ext.width / (float)g_swap_ext.height;
    return a < 1.80f ? 0.0f : a > 2.40f ? 2.40f : a;
}
int gpu_ventana_a_panel(int mx, int my, int *px, int *py) {"""),
('      dw = dw * (uint32_t)zoom / 100u; dh = dh * (uint32_t)zoom / 100u; }\n#endif\n', """      if (pb_pano_proporcion() <= 0.0f) { dw = dw * (uint32_t)zoom / 100u; dh = dh * (uint32_t)zoom / 100u; } }
    uint32_t dw16 = dw, dh16 = dh;   /* p59: cuadro 16:9 (toque) */
    if (w == 720 && pb_pano_proporcion() > 0.0f) { dh = wh; dw = (uint32_t)((float)wh * pb_pano_proporcion() + 0.5f); if (dw > ww) dw = ww; }
#endif
"""),
('g_pres_rect[2] = (int32_t)dw; g_pres_rect[3] = (int32_t)dh;\n', """g_pres_rect[2] = (int32_t)dw; g_pres_rect[3] = (int32_t)dh;
#ifdef __ANDROID__   /* p59 */
    if (dw16 != dw) { g_pres_rect[0] = ((int32_t)ww - (int32_t)dw16) / 2; g_pres_rect[1] = ((int32_t)wh - (int32_t)dh16) / 2; g_pres_rect[2] = (int32_t)dw16; g_pres_rect[3] = (int32_t)dh16; }
#endif
"""),
])
cambios += r59(os.path.join(raiz, 'host', 'hle_display.c'), [
('static void present(uint32_t base, int w, int h, uint32_t pitch, uint32_t format) {\n', """#ifdef __ANDROID__   /* ANDROID p59: proporción de la cámara del juego durante el partido (imagen de 720x408) */
static void pb_pano_camara(int w) {
    extern float pb_pano_proporcion(void);
    static uint32_t pr_de[2], orig[2]; static uint8_t aut[2]; static const uint32_t donde[2] = { 0x81E60CA8u, 0x81E60CACu };
    float a = w == 720 ? pb_pano_proporcion() : 0.0f;
    if (a <= 0.0f && !pr_de[0] && !pr_de[1]) return;
    for (int i = 0; i < 2; i++) {
        uint32_t cam = vita_read32(donde[i]); if (cam < 0x81000000u || !vita_mem_ptr(cam, 0x5B0)) continue;
        uint32_t pr = vita_read32(cam + 0x468); if (pr < 0x81000000u || !vita_mem_ptr(pr, 0x70)) continue;
        vfp_reg v, q; v.u = vita_read32(pr + 0x20); q.f = a;
        if (a > 0.0f) {
            /* +0x6C bit 2 = «proporción automática» (ancho/alto de la imagen). Se copia con la cámara a «RenderCamera», la que
             * dibuja: con él puesto, esa vuelve a 960/544 y la imagen saldría solo estirada. */
            uint8_t fl = vita_read8(pr + 0x6C);
            if (pr_de[i] != pr) aut[i] = 0;
            if (fl & 4) { aut[i] = 4; vita_write8(pr + 0x6C, fl & ~4u); vita_write8(cam + 0x3E0, vita_read8(cam + 0x3E0) | 0x80u); }
            if (v.u == q.u || !(v.f > 1.2f && v.f < 3.0f)) continue;
            if (pr_de[i] != pr) printf("[panoramico] camara %d: %.4f -> %.4f\\n", i, v.f, a);
            pr_de[i] = pr; orig[i] = v.u; vita_write32(pr + 0x20, q.u);
        } else if (pr_de[i]) { if (pr_de[i] == pr) { vita_write32(pr + 0x20, orig[i]); vita_write8(pr + 0x6C, vita_read8(pr + 0x6C) | aut[i]); } pr_de[i] = 0; aut[i] = 0; }
    }
}
#endif
static void present(uint32_t base, int w, int h, uint32_t pitch, uint32_t format) {
"""),
('    maybe_dump();\n\n    /* Limite de frames', """#ifdef __ANDROID__
    pb_pano_camara(w);   /* p59 */
#endif
    maybe_dump();

    /* Limite de frames"""),
])
cambios += r59(os.path.join(raiz, 'host', 'gxm.c'), [
('        viewport[2] = (float)c->tw; viewport[3] = (float)c->th;\n    }\n', """        viewport[2] = (float)c->tw; viewport[3] = (float)c->th;
    }
#ifdef __ANDROID__   /* ANDROID p59: marcador del partido con su forma normal en la imagen panorámica */
    if (c->tw == 720 && c->th == 408 && v->mvp && d.vp_enable && d.depth_func == 7) {
        extern float pb_pano_proporcion(void);
        float a = pb_pano_proporcion(), m[16];
        if (a > 0.0f && read_matrix(c, v->mvp, m) && fabsf(m[12] + 480.0f) < 0.5f && fabsf(m[15] - 480.0f) < 0.5f && fabsf(m[0] - 1.0f) < 0.01f && m[3] == 0.0f) {
            float mn = 1e9f, mx = -1e9f;
            for (int k = 0; k < v->nattr; k++) {
                const Attr *at = &v->attr[k];
                if (at->slot != SLOT_POS || at->stream >= 16 || !streams[at->stream]) continue;
                uint32_t st = v->stride[at->stream], n = maxsrc - crudo_lo + 1;
                const uint8_t *q = (const uint8_t *)vita_mem_ptr(streams[at->stream] + at->offset + crudo_lo * st, (n - 1) * st + comp_size(at->format) * at->comps);
                if (!q) break;
                for (uint32_t i = 0; i < n && i < 1024; i++) {
                    float x[3] = { 0, 0, 0 };
                    for (int ci = 0; ci < at->comps && ci < 3; ci++) x[ci] = read_comp(q + i * st, at->format, ci);
                    float w = m[3] * x[0] + m[7] * x[1] + m[11] * x[2] + m[15], y = w > 1.0f ? (m[0] * x[0] + m[4] * x[1] + m[8] * x[2] + m[12]) / w : -9.0f;
                    if (y < mn) mn = y;
                    if (y > mx) mx = y;
                }
                break;
            }
            if (mn <= mx && !(mn <= -0.99f && mx >= 0.99f)) {
                float k = (960.0f / 544.0f) / a, cx = (float)c->tw * 0.5f;
                viewport[0] = cx + (viewport[0] - cx) * k; viewport[2] *= k;
            }
        }
    }
#endif
"""),
])

# 60. Congelado al cambiar jugadores en el roster (y al crear jugador en RTTS). Los jugadores sin foto se dibujan en 3D y cada
#     cara reserva y suelta un «RTdriver» de 5 MB por fotograma. Los números (UID) de bloque no se reutilizaban: a los 4095
#     pedidos todos fallaban con «SIN MEMORIA» y además se perdía el bloque. Ahora se reutilizan los libres, dando la vuelta a
#     la tabla para no repetir uno recién soltado. Lo mismo con los render targets y objetos de sincronización de GXM.
def r60(ruta, pares):
    b = open(ruta, 'rb').read(); crlf = b'\r\n' in b; t = b.decode('utf-8').replace('\r\n', '\n')
    if 'ANDROID p60' in t: return 0
    for viejo, nuevo_ in pares:
        if t.count(viejo) != 1: print('p60: no encaja en', ruta, repr(viejo[:60])); return 0
        t = t.replace(viejo, nuevo_)
    open(ruta, 'wb').write((t.replace('\n', '\r\n') if crlf else t).encode('utf-8')); return 1
cambios += r60(os.path.join(raiz, 'host', 'hle_kernel.c'), [
('static int g_nuids = 1;\n', """static int g_nuids = 1;   /* ANDROID p60: siguiente número a probar; los libres (0) se reutilizan */
static uint32_t uid_nuevo(uint32_t base) {
    uint32_t uid = 0;
    EnterCriticalSection(&g_mem_cs);
    for (int k = 1; k < 4096 && !uid; k++) {
        int i = g_nuids; g_nuids = i >= 4095 ? 1 : i + 1;
        if (!g_block_uid_base[i]) { g_block_uid_base[i] = base; uid = MEMBLOCK_UID_BASE + (uint32_t)i; }
    }
    LeaveCriticalSection(&g_mem_cs);
    return uid;
}
"""),
("""    if (!base || g_nuids >= 4096) {
""", """    uint32_t uid = base ? uid_nuevo(base) : 0;
    if (base && !uid) block_free_addr(base);
    if (!uid) {
"""),
("""    g_block_uid_base[g_nuids] = base;
    r0 = MEMBLOCK_UID_BASE + (uint32_t)g_nuids++;
    printf("[kernel] AllocMemBlock('%s', 0x%X, %u KB) -> 0x%08X\\n", name, type, size >> 10, base);
""", """    r0 = uid;
    static unsigned pedidos;   /* las caras 3D piden uno por fotograma: solo los primeros y uno de cada 1000 */
    if (++pedidos <= 200 || pedidos % 1000 == 0) {
        printf("[kernel] AllocMemBlock('%s', 0x%X, %u KB) -> 0x%08X (pedido %u)\\n", name, type, size >> 10, base, pedidos);
        if (pedidos > 200) { extern void gxm_cuenta_objetos(void); gxm_cuenta_objetos(); }
    }
"""),
("(i > 0 && i < (uint32_t)g_nuids) ? g_block_uid_base[i] : 0", "(i > 0 && i < 4096u) ? g_block_uid_base[i] : 0"),
("""    block_free_addr(base);
    g_block_uid_base[r0 - MEMBLOCK_UID_BASE] = 0;
""", """    g_block_uid_base[r0 - MEMBLOCK_UID_BASE] = 0;
    block_free_addr(base);
"""),
])
cambios += r60(os.path.join(raiz, 'host', 'gxm.c'), [
("""/* --- GXP -------------------------------------------------------------------- */

""", """/* ANDROID p60: objetos de 0x40 bytes que el juego crea y destruye sin parar (render targets y sincronización de las caras 3D).
 * Lista de libres dentro del propio objeto: +0x38 marca, +0x3C siguiente. */
#define OBJ_VIVO  0x4F56494Fu
#define OBJ_LIBRE 0x4C494252u
static uint32_t g_obj_libre; static unsigned g_obj_reusados;
static volatile char g_obj_cerrojo;
#define OBJ_CIERRA() while (__atomic_test_and_set(&g_obj_cerrojo, __ATOMIC_ACQUIRE)) Sleep(0)
#define OBJ_ABRE()   __atomic_clear(&g_obj_cerrojo, __ATOMIC_RELEASE)
static uint32_t obj40_nuevo(void) {
    OBJ_CIERRA();
    uint32_t a = g_obj_libre;
    if (a) { g_obj_libre = vita_read32(a + 0x3C); memset(vita_mem_ptr(a, 0x40), 0, 0x40); g_obj_reusados++; }
    else a = obj_alloc(0x40);
    if (a) vita_write32(a + 0x38, OBJ_VIVO);
    OBJ_ABRE();
    return a;
}
static void obj40_suelta(uint32_t a) {
    if (!a || !vita_mem_ptr(a, 0x40)) return;
    OBJ_CIERRA();
    if (vita_read32(a + 0x38) == OBJ_VIVO) { vita_write32(a + 0x38, OBJ_LIBRE); vita_write32(a + 0x3C, g_obj_libre); g_obj_libre = a; }
    OBJ_ABRE();
}

/* --- GXP -------------------------------------------------------------------- */

"""),
("""    uint32_t params = r0, out = r1;
    uint32_t self = obj_alloc(0x40);
    if (!self || !vita_mem_ptr(out, 4)) { r0 = GXM_ERR_OUT_OF_MEMORY; return; }
    vita_write32(self, vita_read16(params + 4));
""", """    uint32_t params = r0, out = r1;
    uint32_t self = obj40_nuevo();
    if (!self || !vita_mem_ptr(out, 4)) { obj40_suelta(self); r0 = GXM_ERR_OUT_OF_MEMORY; return; }
    vita_write32(self, vita_read16(params + 4));
"""),
("void vita_hle_sceGxmDestroyRenderTarget(void) { r0 = GXM_OK; }", "void vita_hle_sceGxmDestroyRenderTarget(void) { obj40_suelta(r0); r0 = GXM_OK; }"),
("""    uint32_t self = obj_alloc(0x20);
    if (!self || !vita_mem_ptr(r0, 4)) { r0 = GXM_ERR_OUT_OF_MEMORY; return; }
""", """    uint32_t self = obj40_nuevo();
    if (!self || !vita_mem_ptr(r0, 4)) { obj40_suelta(self); r0 = GXM_ERR_OUT_OF_MEMORY; return; }
"""),
("void vita_hle_sceGxmSyncObjectDestroy(void) { r0 = GXM_OK; }", """void vita_hle_sceGxmSyncObjectDestroy(void) { obj40_suelta(r0); r0 = GXM_OK; }
void gxm_cuenta_objetos(void) {
    printf("[objetos] superficies %d/%d, vprog %d, fprog %d de %d, paletas %d, objetos %u KB de 4096, reutilizados %u\\n",
           g_nsurf, MAX_SURF, g_nvp, g_nfp, MAX_PROGS, *pb_npal(), (g_obj_top - g_obj_base) >> 10, g_obj_reusados);
    fflush(stdout);
}"""),
("static int g_nsurf;\n", "static int g_nsurf;\nstatic int *pb_npal(void);   /* p60 */\n"),
("static int g_npal;\n", "static int g_npal;\nstatic int *pb_npal(void) { return &g_npal; }   /* p60 */\n"),
])

# 61. Congelado al intercambiar dos jugadores sin foto en Roster Control > Player Movement. El juego borra las caras 3D viejas
#     a mitad de una escena y llama a sceGxmFinish. El hilo GPU tiene g_cs desde que empieza la escena hasta que termina, así
#     que el hilo principal se quedaba esperando un cerrojo que solo se suelta cuando él mismo cierra la escena. Con una escena
#     abierta, la espera la hace el hilo GPU (el cerrojo es recursivo) por la cola, y el principal espera a que se vacíe.
def r61(ruta, pares):
    b = open(ruta, 'rb').read(); crlf = b'\r\n' in b; t = b.decode('utf-8').replace('\r\n', '\n')
    if 'ANDROID p61' in t: return 0
    for viejo, nuevo_ in pares:
        if t.count(viejo) != 1: print('p61: no encaja en', ruta, repr(viejo[:60])); return 0
        t = t.replace(viejo, nuevo_)
    open(ruta, 'wb').write((t.replace('\n', '\r\n') if crlf else t).encode('utf-8')); return 1
cambios += r61(os.path.join(raiz, 'host', 'gpu_vk.c'), [
('CQ_WANTRAW = 8, CQ_REPITE = 9 };\n', 'CQ_WANTRAW = 8, CQ_REPITE = 9, CQ_COMPLETA = 10 };\nstatic void cq_completa(uint32_t motivo);   /* ANDROID p61 */\n'),
('            case CQ_WANTRAW: gpu_target_want_raw16(); break;\n', '            case CQ_WANTRAW: gpu_target_want_raw16(); break;\n            case CQ_COMPLETA: cq_completa(q->a[0]); break;   /* p61 */\n'),
('void gpu_sync_all(void) { cq_vacia(); gpu_sync_all_impl(); }\nvoid gpu_sync_all_m(int motivo) { cq_vacia(); gpu_sync_all_m_impl(motivo); }\nvoid gpu_finish_ligero(void) {', """/* p61: con una escena abierta el hilo GPU tiene g_cs hasta que se cierre: que complete él las escenas anteriores. */
static int completa_en_escena(uint32_t motivo) {
    if (!(cq_activo() && pb_async_activo() && g_pb_en_escena)) return 0;
    static unsigned n;
    if (++n == 1 || n % 1000 == 0) printf("[gxm] espera a la GPU con una escena abierta: %u\\n", n);
    cq_simple(CQ_COMPLETA, &motivo, 1);
    cq_vacia();
    return 1;
}
void gpu_sync_all(void) { if (completa_en_escena(3)) return; cq_vacia(); gpu_sync_all_impl(); }
void gpu_sync_all_m(int motivo) { if (completa_en_escena((uint32_t)motivo)) return; cq_vacia(); gpu_sync_all_m_impl(motivo); }
static void finish_ligero_impl(void);
static void cq_completa(uint32_t motivo) { if (motivo == 0x100u) finish_ligero_impl(); else gpu_sync_all_m_impl((int)motivo); }
void gpu_finish_ligero(void) {"""),
('if (!sin_cola) cq_vacia(); }\n    if (!g_ok) return;\n    EnterCriticalSection(&g_cs);\n    for (int k = 0; k < g_nctx; k++) {\n', 'if (completa_en_escena(0x100u)) return; if (!sin_cola) cq_vacia(); }   /* p61 */\n    finish_ligero_impl();\n}\nstatic void finish_ligero_impl(void) {\n    if (!g_ok) return;\n    EnterCriticalSection(&g_cs);\n    for (int k = 0; k < g_nctx; k++) {\n'),
])

# 62. Memoria al arrancar: cada escena en vuelo reservaba 16384 + 32768 conjuntos de descriptores (~170 MB por escena en el
#     Adreno 730, ~1,7 GB con 10) y desde el p55 (conjuntos permanentes) apenas se usan. Ahora empieza con pools pequeños y, si
#     una escena los llena, crea para ella uno del tamaño de antes: no se pierde ningún dibujo. PB_POOLS_DIV=1 vuelve atrás.
def r62(ruta, pares):
    b = open(ruta, 'rb').read(); crlf = b'\r\n' in b; t = b.decode('utf-8').replace('\r\n', '\n')
    if 'ANDROID p62' in t: return 0
    for viejo, nuevo_ in pares:
        if t.count(viejo) != 1: print('p62: no encaja en', ruta, repr(viejo[:60])); return 0
        t = t.replace(viejo, nuevo_)
    open(ruta, 'wb').write((t.replace('\n', '\r\n') if crlf else t).encode('utf-8')); return 1
cambios += r62(os.path.join(raiz, 'host', 'gpu_vk.c'), [
('    VkDescriptorPool dp2, dp3;\n', '    VkDescriptorPool dp2, dp3;\n    VkDescriptorPool mas[2];   /* ANDROID p62: pool grande, solo si una escena llena el pequeño */\n    uint8_t mas_usado[2];\n'),
('static VkDescriptorPool g_dpool3, g_dpool3_fijo, g_dpool_dyn;\n', 'static VkDescriptorPool g_dpool3, g_dpool3_fijo, g_dpool_dyn;\nstatic VkResult ds_pide(VkDescriptorSetAllocateInfo *ai, int cual, VkDescriptorSet *s);   /* p62 */\n'),
('        VkDescriptorPoolSize ps2[2] = { { VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 8192 },\n                                        { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 8192 * 16 } };\n',
 '        const char *pd = getenv("PB_POOLS_DIV"); const uint32_t peq = pd && atoi(pd) > 0 && atoi(pd) <= 4096 ? (uint32_t)atoi(pd) : 32u;   /* p62 */\n        VkDescriptorPoolSize ps2[2] = { { VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 8192 / peq },\n                                        { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 8192 * 16 / peq } };\n'),
('dp2.maxSets = 16384; dp2.poolSizeCount = 2;', 'dp2.maxSets = 16384 / peq; dp2.poolSizeCount = 2;'),
('        VkDescriptorPoolSize ps3[3] = { { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, 32768 }, { PB_SB_DYN, 32768 },\n                                        { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 16384 * 16 } };\n',
 '        VkDescriptorPoolSize ps3[3] = { { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, 32768 / peq }, { PB_SB_DYN, 32768 / peq },\n                                        { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 16384 * 16 / peq } };\n'),
('dp3.maxSets = 32768; dp3.poolSizeCount = 3;', 'dp3.maxSets = 32768 / peq; dp3.poolSizeCount = 3;'),
('    if (vkAllocateDescriptorSets(g_dev, &ai, sets) != VK_SUCCESS) return;\n', '    if (ds_pide(&ai, 0, sets) != VK_SUCCESS) return;\n'),
('            if (vkAllocateDescriptorSets(g_dev, &ai, &sets[1]) != VK_SUCCESS) { g_drop_ds++; return; }\n', '            if (ds_pide(&ai, 1, &sets[1]) != VK_SUCCESS) { g_drop_ds++; return; }\n'),
('        if (vkAllocateDescriptorSets(g_dev, &ai, sets) != VK_SUCCESS) { g_drop_ds++; return; }\n', '        if (ds_pide(&ai, 1, sets) != VK_SUCCESS) { g_drop_ds++; return; }\n'),
('    vkResetDescriptorPool(g_dev, g_dpool3, 0);\n    g_texset_esc++;\n', """    vkResetDescriptorPool(g_dev, g_dpool3, 0);
    for (int i = 0; i < 2; i++) if (g_ctx[g_ctx_i].mas_usado[i]) {   /* p62 */
        vkResetDescriptorPool(g_dev, g_ctx[g_ctx_i].mas[i], 0); g_ctx[g_ctx_i].mas_usado[i] = 0;
    }
    g_texset_esc++;
"""),
('static VkPipeline pipeline_for_l(const GpuDraw *d, uint16_t vsm, uint16_t fsm, uint8_t nattr, uint8_t v3k, uint16_t uint_mask, uint16_t vlay);\n',
 """/* p62: conjunto de descriptores de la escena; si el pool pequeño se llena, uno grande para esa escena (cual: 0 = dp2, 1 = dp3). */
static VkResult ds_pide(VkDescriptorSetAllocateInfo *ai, int cual, VkDescriptorSet *s) {
    VkResult r = vkAllocateDescriptorSets(g_dev, ai, s);
    GCtx *c = &g_ctx[g_ctx_i];
    if (r == VK_SUCCESS || c->mas_usado[cual]) return r;
    if (!c->mas[cual]) {
        VkDescriptorPoolSize p2[2] = { { VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 8192 }, { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 8192 * 16 } };
        VkDescriptorPoolSize p3[3] = { { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC, 32768 }, { PB_SB_DYN, 32768 },
                                       { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 16384 * 16 } };
        VkDescriptorPoolCreateInfo d = { VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO };
        d.maxSets = cual ? 32768 : 16384; d.poolSizeCount = cual ? 3 : 2; d.pPoolSizes = cual ? p3 : p2;
        VkResult q = vkCreateDescriptorPool(g_dev, &d, NULL, &c->mas[cual]);
        printf("[gpu] pool de descriptores %d ampliado en la escena %d: %d\\n", cual, g_ctx_i, (int)q); fflush(stdout);
        if (q != VK_SUCCESS) { c->mas[cual] = VK_NULL_HANDLE; return r; }
    }
    c->mas_usado[cual] = 1;
    if (cual) g_dpool3 = c->mas[1]; else g_dpool2 = c->mas[0];   /* el resto de la escena; la siguiente vuelve al pequeño */
    ai->descriptorPool = c->mas[cual];
    return vkAllocateDescriptorSets(g_dev, ai, s);
}
static VkPipeline pipeline_for_l(const GpuDraw *d, uint16_t vsm, uint16_t fsm, uint8_t nattr, uint8_t v3k, uint16_t uint_mask, uint16_t vlay);
"""),
])

# 63. Menú dentro del juego (0.4.0): al guardar opciones con el juego abierto, Java sube pb_opc_gen (stubs_android.c) y cada
#     sitio que tenía su opción guardada la vuelve a leer. La resolución no destruye nada: las superficies del tamaño anterior
#     se apartan (pb_ret) y se reutilizan si se vuelve a él. Con el menú abierto el juego y su sonido esperan (pb_pausa_*).
def r63(ruta, pares):
    b = open(ruta, 'rb').read(); crlf = b'\r\n' in b; t = b.decode('utf-8').replace('\r\n', '\n')
    if 'ANDROID p63' in t: return 0
    for viejo, nuevo_ in pares:
        if t.count(viejo) != 1: print('p63: no encaja en', ruta, t.count(viejo), repr(viejo[:60])); return 0
        t = t.replace(viejo, nuevo_)
    open(ruta, 'wb').write((t.replace('\n', '\r\n') if crlf else t).encode('utf-8')); return 1
RELEE63 = """#ifdef __ANDROID__   /* ANDROID p63: si se guardaron opciones con el juego abierto, v = -1 (se vuelve a leer) */
extern volatile unsigned pb_opc_gen;
#define PB_RELEE(v) do { static unsigned g_; unsigned n_ = pb_opc_gen; if (g_ != n_) { g_ = n_; (v) = -1; } } while (0)
#else
#define PB_RELEE(v) do { } while (0)
#endif
"""
cambios += r63(os.path.join(raiz, 'host', 'gpu_vk.c'), [
('static volatile int32_t g_pres_rect[4];\n', 'static volatile int32_t g_pres_rect[4];\n' + RELEE63),
('#define MAX_TARGETS  64\n', '#define MAX_TARGETS  112   /* ANDROID p63: 64 + las apartadas de otras dos resoluciones (~10 cada una; se vieron 59 usadas) */\n'),
('static Target g_targets[MAX_TARGETS];\n', 'static Target g_targets[MAX_TARGETS];\nstatic int g_tgt_n;   /* p63: hasta dónde hay superficies usadas (las búsquedas de cada dibujo no miran más allá) */\n'),
('        Target *t = &g_targets[i];\n        t->addr = addr; t->w = w;', '        Target *t = &g_targets[i];\n        if (i >= g_tgt_n) g_tgt_n = i + 1;   /* p63 */\n        t->addr = addr; t->w = w;'),
('    Target *g = NULL;\n    for (int i = 0; i < MAX_TARGETS; i++)\n', '    Target *g = NULL;\n    for (int i = 0; i < g_tgt_n; i++)   /* p63 */\n'),
('    for (int i = 0; i < MAX_TARGETS; i++) {\n        Target *g = &g_targets[i];\n        if (traza', '    for (int i = 0; i < g_tgt_n; i++) {   /* p63 */\n        Target *g = &g_targets[i];\n        if (traza'),
('float pb_pano_proporcion(void) {\n    static int on = -1;\n', 'float pb_pano_proporcion(void) {\n    static int on = -1;\n    PB_RELEE(on);\n'),
('static int sombra_jugadores_on(void) {\n    static int on = -1;\n', 'static int sombra_jugadores_on(void) {\n    static int on = -1;\n    PB_RELEE(on);\n'),
('    uint32_t pb_ufr; uint16_t pb_nfr; ', '    uint8_t pb_ret;                                           /* ANDROID p63: apartada (es de otra resolución) */\n    uint32_t pb_ufr; uint16_t pb_nfr; '),
("""static Target *target_for(uint32_t addr, uint32_t w, uint32_t h, int tf) {
    for (int i = 0; i < MAX_TARGETS; i++)
        if (g_targets[i].img && g_targets[i].addr == addr && g_targets[i].w == w && g_targets[i].h == h && g_targets[i].tf == tf)
""", """static Target *target_for(uint32_t addr, uint32_t w, uint32_t h, int tf) {
    for (int i = 0; i < MAX_TARGETS; i++)
#ifdef __ANDROID__
        if (!g_targets[i].pb_ret)   /* p63 */
#endif
        if (g_targets[i].img && g_targets[i].addr == addr && g_targets[i].w == w && g_targets[i].h == h && g_targets[i].tf == tf)
"""),
("""static int pp_img(PpImg *p, uint32_t w, uint32_t h) {
    if (p->img && p->w == w && p->h == h) return 1;
    if (p->img) {
        vkDeviceWaitIdle(g_dev);
""", """static int pp_img(PpImg *p, uint32_t w, uint32_t h) {
    if (p->img && p->w == w && p->h == h) return 1;
    if (p->img) {
        vkDeviceWaitIdle(g_dev);
        if (p == &g_pp_mid) g_pp_mid_bound = VK_NULL_HANDLE;   /* p63: la vista nueva puede salir con el mismo número */
"""),
('static void osd_record(VkCommandBuffer cb, VkImage dst) {\n', 'static void osd_record(VkCommandBuffer cb, VkImage dst) {\n    PB_RELEE(g_osd_fps);\n'),
("""    if (g_pb_fondo == 1) { LeaveCriticalSection(&g_cs); return; }
""", """    { static unsigned gen; if (gen != pb_opc_gen) { gen = pb_opc_gen; pb_opciones_gpu(); } }   /* p63 */
    /* p63: al volver a la app la ventana puede nacer con las barras de Android aún puestas (2241x954 en vez de 2316x1080) y
     * la imagen se quedaba deformada: durante ~10 s se mira si ya mide otra cosa y se rehace. */
    static int mira;
    if (g_pb_fondo == 2) mira = 300;
    else if (g_pb_fondo == 0 && mira > 0 && --mira % 15 == 0 && g_surface && g_swap) {
        VkSurfaceCapabilitiesKHR sc;
        if (vkGetPhysicalDeviceSurfaceCapabilitiesKHR(g_phys, g_surface, &sc) == VK_SUCCESS && sc.currentExtent.width != UINT32_MAX &&
            sc.currentExtent.width && sc.currentExtent.height &&
            (sc.currentExtent.width != g_swap_ext.width || sc.currentExtent.height != g_swap_ext.height)) {
            printf("[gpu] p63: la ventana ahora mide %ux%u, se rehace\\n", sc.currentExtent.width, sc.currentExtent.height); fflush(stdout);
            g_pb_fondo_t = SDL_GetTicks() - 1000u; g_pb_fondo = 2;
        }
    }
    if (g_pb_fondo == 1) { LeaveCriticalSection(&g_cs); return; }
"""),
("""/* Graba la copia del rótulo a la imagen de la ventana (ya en TRANSFER_DST). */
""", """#ifdef __ANDROID__   /* p63: opciones del pase final y resolución interna con el juego abierto (hilo GPU, entre fotogramas) */
static void pb_opciones_gpu(void) {
    if (g_pp_ok >= 0) g_pp_fxaa = pp_opt("MLB15_SUAVIZADO", "suavizado", 1) ? 1.0f : 0.0f;
    if (env_cached("MLB15_RESOLUCION") || getenv("PB_RES15")) return;   /* pruebas: manda la variable */
    int r = launcher_ini_int("video", "resolucion", 1), media = launcher_ini_int("video", "media", 0);
    uint32_t n = r < 1 ? 1u : r > 4 ? 4u : (uint32_t)r, n2 = n * 2u;
    if (media && n <= 2) { n = 2u; n2 = 3u; }
    if (n2 == g_res2) return;
    ctx_complete_all();
    vkDeviceWaitIdle(g_dev);
    int apartadas = 0, vueltas = 0;
    extern int port_display_is_framebuf(uint32_t addr);
    for (int i = 0; i < MAX_TARGETS; i++) {
        Target *t = &g_targets[i];
        if (!t->img || !(t->pb_res2 > 2 || pb_res_tamano(t->w, t->h) || port_display_is_framebuf(t->addr))) continue;
        int fuera = t->pb_res2 != n2;
        if (fuera == t->pb_ret) continue;
        t->pb_ret = (uint8_t)fuera; t->drawn = 0; t->stamp = 0; t->dsaddr = 0;   /* al volver a usarse empieza de cero */
        if (fuera) apartadas++; else vueltas++;
    }
    g_res = n; g_res2 = n2;
    printf("[gpu] p63: resolución interna x%s sin cerrar el juego (%d superficies apartadas, %d reutilizadas)\\n",
           n2 == 3u ? "1,5" : n == 1 ? "1" : "2", apartadas, vueltas); fflush(stdout);
}
#endif
/* Graba la copia del rótulo a la imagen de la ventana (ya en TRANSFER_DST). */
"""),
])
cambios += r63(os.path.join(raiz, 'host', 'gxm.c'), [
('#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (sin público, [android] publico=0) */\n', RELEE63 + '#ifdef __ANDROID__   /* ANDROID: parches/aplicar.py (sin público, [android] publico=0) */\n'),
('    static struct { uint32_t gxp; int8_t es; } cache[512];\n    if (on < 0) {\n        extern int launcher_ini_int(const char *section, const char *key, int def);\n        const char *e = getenv("PB_PUBLICO");\n',
 '    static struct { uint32_t gxp; int8_t es; } cache[512];\n    PB_RELEE(on);\n    if (on < 0) {\n        extern int launcher_ini_int(const char *section, const char *key, int def);\n        const char *e = getenv("PB_PUBLICO");\n'),
])
cambios += r63(os.path.join(raiz, 'host', 'hle_display.c'), [
('#ifdef __ANDROID__\n    pb_pano_camara(w);   /* p59 */\n#endif\n', """#ifdef __ANDROID__
    pb_pano_camara(w);   /* p59 */
    {   /* ANDROID p63: menú dentro del juego */
        extern void pb_pausa_juego(void); pb_pausa_juego();
        extern volatile unsigned pb_opc_gen; static unsigned gen;
        if (gen != pb_opc_gen) {
            gen = pb_opc_gen;
            extern int launcher_ini_int(const char *section, const char *key, int def);
            int m = launcher_ini_int("video", "fps_max", 60);
            if (!getenv("MLB15_FPS") && m >= 10 && m <= 240) g_fps_limit = (double)m;
        }
    }
#endif
"""),
])
cambios += r63(os.path.join(raiz, 'host', 'hle_audio.c'), [
('    SDL_QueueAudio(g_dev, tmp, block);\n    r0 = 0;\n', """#ifdef __ANDROID__   /* ANDROID p63: callado mientras el menú dentro del juego está abierto */
    { extern void pb_pausa_audio(void); pb_pausa_audio(); }
#endif
    SDL_QueueAudio(g_dev, tmp, block);
    r0 = 0;
"""),
])

print(f'parches de Android: {cambios} cambios')
