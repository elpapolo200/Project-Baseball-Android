# Prueba descartada el 2026-12-22 (ver docs/PLAN_OPTIMIZACION.md, "Estadio ligero"). Se ejecuta desde port/host y modifica gxm.c y gpu_vk.c: copiarlos antes.
g='gxm.c'; s=open(g,encoding='utf-8',newline='').read(); crlf='\r\n' in s; s=s.replace('\r\n','\n')
def r(s,a,b):
    assert s.count(a)==1,(s.count(a),a[:70]); return s.replace(a,b)
fn='''
/* PRUEBA «estadio ligero» (PB_LIGERO=1 alterna modos por fotograma, PB_LIGERO_MODO=n fija uno) */
int g_pb_modo;
static int pb_ligero(Ctx *c, VProg *v, FProg *f, const uint32_t streams[16], const uint8_t *ip, uint32_t idata, uint32_t n, int u32) {
    static int on = -1, fijo = -1; static unsigned esc = ~0u, nesc;
    static unsigned quit[5], quiti[5], tot[5], toti[5], cua[5];
    if (on < 0) { const char *e = getenv("PB_LIGERO_MODO"); if (e && *e) fijo = atoi(e); on = fijo >= 0 || getenv("PB_LIGERO") != NULL; }
    if (!on || c->tw != 720) return 0;
    if (esc != g_scenes) {
        esc = g_scenes; nesc++; g_pb_modo = fijo >= 0 ? fijo : (int)(nesc % 5); cua[g_pb_modo]++;
        if (nesc % 600 == 0) { printf("[ligero]");
            for (int i = 0; i < 5; i++) if (cua[i]) printf(" m%d: quita %u/%u dib %u/%u idx;", i, quit[i] / cua[i], tot[i] / cua[i], quiti[i] / cua[i], toti[i] / cua[i]);
            printf("\\n"); memset(quit, 0, sizeof quit); memset(quiti, 0, sizeof quiti); memset(tot, 0, sizeof tot); memset(toti, 0, sizeof toti); memset(cua, 0, sizeof cua); }
    }
    if (!v->mvp || v->skin) return 0;
    static struct { uint32_t gxp; int8_t es; } pc[512];
    uint32_t h = (f->gxp >> 4) & 511;
    if (pc[h].gxp != f->gxp) { pc[h].gxp = f->gxp; pc[h].es = gxp_find(f->gxp, "Lightmap0") ? 1 : 0; }
    if (!pc[h].es) return 0;
    int m = g_pb_modo; tot[m]++; toti[m] += n;
    if (m == 0) return 0;
    if (m == 4) { quit[m]++; quiti[m] += n; return 1; }
    const Attr *a = NULL; for (int k = 0; k < v->nattr; k++) if (v->attr[k].slot == SLOT_POS) a = &v->attr[k];
    if (!a || a->comps < 3 || !streams[a->stream & 15]) return 0;
    uint32_t base = streams[a->stream & 15] + a->offset, st = v->stride[a->stream & 15];
    static struct { uint32_t b, i, n; float lo[3], hi[3]; } bc[4096];
    uint32_t q = ((base ^ idata * 31u ^ n * 7u) * 2654435761u) >> 20;
    if (bc[q].b != base || bc[q].i != idata || bc[q].n != n) {
        float lo[3] = { 1e30f, 1e30f, 1e30f }, hi[3] = { -1e30f, -1e30f, -1e30f };
        for (uint32_t i = 0; i < n; i++) {
            uint32_t x; if (u32) memcpy(&x, ip + 4 * i, 4); else { uint16_t w; memcpy(&w, ip + 2 * i, 2); if (w == 0xFFFF) continue; x = w; }
            const uint8_t *p = (const uint8_t *)vita_mem_ptr(base + x * st, 12); if (!p) return 0;
            for (int k = 0; k < 3; k++) { float y = read_comp(p, a->format, k); if (y < lo[k]) lo[k] = y; if (y > hi[k]) hi[k] = y; }
        }
        bc[q].b = base; bc[q].i = idata; bc[q].n = n; memcpy(bc[q].lo, lo, 12); memcpy(bc[q].hi, hi, 12);
    }
    float raw[16], M[16]; if (!read_matrix(c, v->mvp, raw)) return 0; to_glsl(raw, M);
    float x0 = 1e30f, x1 = -1e30f, y0 = 1e30f, y1 = -1e30f;
    for (int k = 0; k < 8; k++) {
        float p[3] = { k & 1 ? bc[q].hi[0] : bc[q].lo[0], k & 2 ? bc[q].hi[1] : bc[q].lo[1], k & 4 ? bc[q].hi[2] : bc[q].lo[2] };
        float w = M[3] * p[0] + M[7] * p[1] + M[11] * p[2] + M[15]; if (!(w > 0.01f)) return 0;   /* cerca o detrás: se queda */
        float x = (M[0] * p[0] + M[4] * p[1] + M[8] * p[2] + M[12]) / w, y = (M[1] * p[0] + M[5] * p[1] + M[9] * p[2] + M[13]) / w;
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    float dx = (x1 - x0) * 0.5f * 1.765f, dy = (y1 - y0) * 0.5f, t = dx > dy ? dx : dy;
    if (t < (m == 1 ? 0.02f : m == 2 ? 0.04f : 0.08f)) { quit[m]++; quiti[m] += n; return 1; }
    return 0;
}
'''
s=r(s,'static int pb_sin_publico(Ctx *c, FProg *f) {', fn.lstrip('\n')+'static int pb_sin_publico(Ctx *c, FProg *f) {')
a='''    /* Solo los vértices que usan los índices, renumerados 0..nvb-1'''
s=r(s,a,'''#ifdef __ANDROID__
    if (pb_ligero(c, v, f, streams, ip, idata, icount, u32)) { g_skipped++; return; }
#endif
'''+a)
open(g,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n') if crlf else s)
g='gpu_vk.c'; s=open(g,encoding='utf-8',newline='').read(); crlf='\r\n' in s; s=s.replace('\r\n','\n')
s=r(s,'cq_simple(CQ_END, NULL, 0); return;\n    }\n','{ extern int g_pb_modo; uint32_t mo = (uint32_t)g_pb_modo; cq_simple(CQ_END, &mo, 1); } return;\n    }\n') if s.count('cq_simple(CQ_END, NULL, 0); return;\n    }\n')==1 else s
import re
print([l.strip()[:150] for l in s.split('\n') if 'CQ_END' in l])
s=r(s,'case CQ_END:','case CQ_END: g_pb_modo_gpu = (int)q->a[0];')
s=r(s,'static uint8_t pb_ts_ok[NCTX];','static uint8_t pb_ts_ok[NCTX]; static int g_pb_modo_gpu;')
s=r(s,'pb_ts_res[g_ctx_i] = (uint8_t)(t->resident ? 1 : PB_FB_SOLO_GPU(t) ? 2 : 0);','pb_ts_res[g_ctx_i] = (uint8_t)((t->resident ? 1 : PB_FB_SOLO_GPU(t) ? 2 : 0) + (t->w == 720 ? 10 * g_pb_modo_gpu : 0));')
s=r(s,'pb_ts_tab[m].res == 1 ? "res"','pb_ts_tab[m].res >= 10 ? (const char *[]){"","m1","m2","m3","m4"}[pb_ts_tab[m].res / 10] : pb_ts_tab[m].res == 1 ? "res"')
open(g,'w',encoding='utf-8',newline='').write(s.replace('\n','\r\n') if crlf else s)
