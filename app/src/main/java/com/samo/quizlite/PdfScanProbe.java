package com.samo.quizlite;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.pdf.PdfRenderer;
import android.os.ParcelFileDescriptor;

import java.io.File;
import java.io.FileOutputStream;

/**
 * Scan/scan-less detection for imported PDFs, using the platform PdfRenderer.
 *
 * Zero APK dependency, zero model. We render the first three pages at low resolution,
 * measure the share of dark (ink) pixels, and combine that with how many characters the
 * text layer actually yielded. A page with visible ink but almost no extractable text is
 * a scan / image-only PDF -- exactly the case the text extractor cannot handle.
 *
 * This is the L1 "platform capability" tier from the端侧 research report: it does NOT
 * do OCR, it only makes the failure explicit and offers the user a preview + a
 * "deep recognition" affordance (which records demand for a future optional OCR pack).
 */
public final class PdfScanProbe {
    private PdfScanProbe() {}

    public enum Verdict { TEXT_OK, LIKELY_SCAN, UNREADABLE }

    public static final class Result {
        public Verdict verdict = Verdict.UNREADABLE;
        public int pages;
        public double darkRatio;
        public Bitmap preview;          // first page; caller must recycle it
        public String message = "";
    }

    private static final int PROBE_WIDTH = 420;
    private static final int PROBE_PAGES = 3;
    /** Below this many extracted characters we treat the text layer as effectively absent. */
    public static final int MIN_TEXT_CHARS = 20;

    public static Result probe(Context ctx, byte[] pdf, int textLayerChars) {
        Result r = new Result();
        File tmp = null;
        ParcelFileDescriptor pfd = null;
        PdfRenderer renderer = null;
        try {
            tmp = new File(ctx.getCacheDir(), "scanprobe_" + System.nanoTime() + ".pdf");
            try (FileOutputStream fos = new FileOutputStream(tmp)) {
                fos.write(pdf);
            }
            pfd = ParcelFileDescriptor.open(tmp, ParcelFileDescriptor.MODE_READ_ONLY);
            renderer = new PdfRenderer(pfd);
            r.pages = renderer.getPageCount();
            int n = Math.min(PROBE_PAGES, r.pages);
            double sum = 0;
            for (int i = 0; i < n; i++) {
                PdfRenderer.Page page = renderer.openPage(i);
                int pw = Math.max(1, page.getWidth());
                int ph = Math.max(1, page.getHeight());
                int w = PROBE_WIDTH;
                int h = Math.max(1, Math.round(w * (float) ph / pw));
                Bitmap bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
                page.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
                page.close();
                sum += darkRatio(bmp);
                if (i == 0) r.preview = bmp;
                else bmp.recycle();
            }
            r.darkRatio = n == 0 ? 0 : sum / n;

            boolean hasInk = r.darkRatio > 0.008;
            if (textLayerChars < MIN_TEXT_CHARS) {
                r.verdict = Verdict.LIKELY_SCAN;
                r.message = hasInk
                        ? "检测到页面有内容，但几乎抽不出文字（共 " + r.pages + " 页，墨迹占比约 "
                                + pct(r.darkRatio) + "）：基本可以判定是扫描件或图片型 PDF。"
                        : "前几页几乎没有文字也没有墨迹（共 " + r.pages + " 页）：可能是空白页、"
                                + "加密文档，或文字层损坏。";
            } else {
                r.verdict = Verdict.TEXT_OK;
                r.message = "检测到可用的文字层（共 " + r.pages + " 页，墨迹占比约 "
                        + pct(r.darkRatio) + "）。";
            }
        } catch (Throwable t) {
            if (r.preview != null) { r.preview.recycle(); r.preview = null; }
            r.verdict = Verdict.UNREADABLE;
            r.message = "系统 PDF 渲染器无法打开这个文件（可能已加密、损坏或不是 PDF）："
                    + (t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage());
        } finally {
            if (renderer != null) { try { renderer.close(); } catch (Throwable ignored) {} }
            if (pfd != null) { try { pfd.close(); } catch (Throwable ignored) {} }
            if (tmp != null) { try { tmp.delete(); } catch (Throwable ignored) {} }
        }
        return r;
    }

    private static String pct(double d) {
        return String.format(java.util.Locale.US, "%.1f%%", d * 100);
    }

    /** Share of sampled pixels darker than mid-grey. Cheap: stride 4 over one channel. */
    static double darkRatio(Bitmap bmp) {
        int w = bmp.getWidth(), h = bmp.getHeight();
        int[] row = new int[w];
        long dark = 0, total = 0;
        for (int y = 0; y < h; y += 3) {
            bmp.getPixels(row, 0, w, 0, y, w, 1);
            for (int x = 0; x < w; x += 3) {
                int c = row[x];
                int r = (c >> 16) & 0xFF, g = (c >> 8) & 0xFF, b = c & 0xFF;
                int lum = (r * 299 + g * 587 + b * 114) / 1000;
                if (lum < 170) dark++;
                total++;
            }
        }
        return total == 0 ? 0 : (double) dark / total;
    }
}
