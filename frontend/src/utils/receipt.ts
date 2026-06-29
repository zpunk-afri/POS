/**
 * Receipt HTML rendering + native print/share helpers.
 *
 * Uses expo-print to render the receipt to a PDF (native) and expo-sharing to
 * trigger the OS share-sheet. On web (preview build), we fall back to opening a
 * print dialog with the same HTML so the flow is still validatable in tests.
 */
import { Platform } from "react-native";
import * as Print from "expo-print";
import * as Sharing from "expo-sharing";

import type { Sale } from "@/src/api/client";
import { formatRp } from "@/src/utils/format";

const METHOD_LABEL: Record<string, string> = {
  cash: "Tunai",
  qris: "QRIS",
  transfer: "Transfer Bank",
  ewallet: "E-Wallet",
  edc: "Kartu / EDC",
};

export function methodLabel(code: string): string {
  return METHOD_LABEL[code] ?? code.toUpperCase();
}

export type ReceiptMeta = {
  sale: Sale;
  outletName: string;
  cashierName: string;
  shopName?: string;
};

export function renderReceiptHtml({ sale, outletName, cashierName, shopName = "eAZE Coffee" }: ReceiptMeta): string {
  const tgl = new Date(sale.created_at).toLocaleString("id-ID", {
    day: "2-digit", month: "2-digit", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
  const itemsHtml = sale.items
    .map(
      (it) => `
      <tr>
        <td class="cell-left">${it.qty}× ${escapeHtml(it.product_name)}</td>
        <td class="cell-right">${formatRp(it.line_total)}</td>
      </tr>`
    )
    .join("");
  const paymentsHtml = sale.payments
    .map(
      (p) => `
      <tr>
        <td class="cell-left">${escapeHtml(methodLabel(p.method))}${p.reference_no ? ` <span class="muted">(${escapeHtml(p.reference_no)})</span>` : ""}</td>
        <td class="cell-right">${formatRp(p.amount)}</td>
      </tr>`
    )
    .join("");
  return `<!doctype html>
<html lang="id">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Struk ${escapeHtml(sale.receipt_no)}</title>
    <style>
      * { box-sizing: border-box; }
      body {
        font-family: 'SF Mono', 'Courier New', Menlo, monospace;
        max-width: 320px; margin: 0 auto; padding: 16px;
        color: #111; background: #fff;
      }
      .center { text-align: center; }
      .right { text-align: right; }
      h1 { font-size: 16px; margin: 4px 0; letter-spacing: 0.5px; }
      .meta { font-size: 11px; color: #555; margin-bottom: 6px; }
      table { width: 100%; border-collapse: collapse; font-size: 12px; }
      .cell-left { text-align: left; padding: 2px 0; }
      .cell-right { text-align: right; padding: 2px 0; white-space: nowrap; }
      .divider { border: none; border-top: 1px dashed #999; margin: 8px 0; }
      .totals td { font-weight: 600; padding-top: 4px; }
      .grand td { font-weight: 800; font-size: 14px; padding-top: 6px; }
      .muted { color: #888; font-size: 10px; }
      .footer { margin-top: 12px; text-align: center; font-size: 11px; color: #444; }
      .receipt-no { font-size: 12px; font-weight: 700; letter-spacing: 1px; }
    </style>
  </head>
  <body>
    <div class="center">
      <h1>${escapeHtml(shopName)}</h1>
      <div class="meta">${escapeHtml(outletName)}</div>
      <div class="meta">Jl. Senopati No. 21, Jakarta Selatan</div>
      <hr class="divider" />
      <div class="receipt-no">${escapeHtml(sale.receipt_no)}</div>
      <div class="meta">${tgl} · Kasir: ${escapeHtml(cashierName)}</div>
    </div>
    <hr class="divider" />
    <table>${itemsHtml}</table>
    <hr class="divider" />
    <table class="totals">
      <tr><td class="cell-left">Subtotal</td><td class="cell-right">${formatRp(sale.subtotal)}</td></tr>
      ${sale.discount_total > 0 ? `<tr><td class="cell-left">Diskon</td><td class="cell-right">- ${formatRp(sale.discount_total)}</td></tr>` : ""}
      <tr><td class="cell-left">PPN 11%</td><td class="cell-right">${formatRp(sale.tax_total)}</td></tr>
      <tr class="grand"><td class="cell-left">TOTAL</td><td class="cell-right">${formatRp(sale.total)}</td></tr>
    </table>
    <hr class="divider" />
    <table>${paymentsHtml}</table>
    ${sale.change_amount > 0 ? `<table><tr><td class="cell-left">Kembalian</td><td class="cell-right">${formatRp(sale.change_amount)}</td></tr></table>` : ""}
    <hr class="divider" />
    <div class="footer">
      Terima kasih telah berbelanja!<br />
      Simpan struk ini sebagai bukti pembayaran.
    </div>
  </body>
</html>`;
}

function escapeHtml(s: string): string {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

/**
 * Print the receipt. On native this opens the system print sheet via expo-print.
 * On web (preview/tests), opens a new window and triggers window.print().
 */
export async function printReceipt(meta: ReceiptMeta): Promise<{ ok: boolean; reason?: string }> {
  const html = renderReceiptHtml(meta);
  try {
    if (Platform.OS === "web") {
      const w = window.open("", "_blank", "width=380,height=600");
      if (!w) return { ok: false, reason: "popup-blocked" };
      w.document.open();
      w.document.write(html);
      w.document.close();
      // Allow assets to load before print.
      setTimeout(() => {
        try { w.focus(); w.print(); } catch { /* user-cancel */ }
      }, 200);
      return { ok: true };
    }
    await Print.printAsync({ html });
    return { ok: true };
  } catch (e: any) {
    return { ok: false, reason: e?.message ?? "print-failed" };
  }
}

/**
 * Share the receipt as a PDF (native) or fall back to a data: URL link (web).
 */
export async function shareReceipt(meta: ReceiptMeta): Promise<{ ok: boolean; reason?: string }> {
  const html = renderReceiptHtml(meta);
  try {
    if (Platform.OS === "web") {
      // Use Web Share API if available, otherwise download the HTML file.
      const blob = new Blob([html], { type: "text/html" });
      const file = new File([blob], `${meta.sale.receipt_no}.html`, { type: "text/html" });
      const nav: any = navigator;
      if (nav.canShare && nav.canShare({ files: [file] })) {
        await nav.share({ files: [file], title: `Struk ${meta.sale.receipt_no}`, text: "Struk pembayaran SmartPOS" });
        return { ok: true };
      }
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${meta.sale.receipt_no}.html`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      return { ok: true };
    }
    const { uri } = await Print.printToFileAsync({ html });
    const available = await Sharing.isAvailableAsync();
    if (!available) return { ok: false, reason: "sharing-unavailable" };
    await Sharing.shareAsync(uri, {
      UTI: "com.adobe.pdf",
      mimeType: "application/pdf",
      dialogTitle: `Struk ${meta.sale.receipt_no}`,
    });
    return { ok: true };
  } catch (e: any) {
    return { ok: false, reason: e?.message ?? "share-failed" };
  }
}
