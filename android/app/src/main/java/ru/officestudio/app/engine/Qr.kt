package ru.officestudio.app.engine

import android.graphics.Bitmap
import android.graphics.Color
import com.google.zxing.BarcodeFormat
import com.google.zxing.BinaryBitmap
import com.google.zxing.DecodeHintType
import com.google.zxing.EncodeHintType
import com.google.zxing.MultiFormatReader
import com.google.zxing.MultiFormatWriter
import com.google.zxing.RGBLuminanceSource
import com.google.zxing.Result
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.multi.GenericMultipleBarcodeReader
import com.google.zxing.qrcode.decoder.ErrorCorrectionLevel

object Qr {
    fun encode(text: String, format: BarcodeFormat, size: Int, height: Int = size): Bitmap {
        val hints = mapOf(EncodeHintType.CHARACTER_SET to "UTF-8", EncodeHintType.MARGIN to 2,
            EncodeHintType.ERROR_CORRECTION to if (format == BarcodeFormat.QR_CODE) ErrorCorrectionLevel.M else null).filterValues { it != null }
        val m = MultiFormatWriter().encode(text, format, size, height, hints)
        val w = m.width; val h = m.height
        val px = IntArray(w * h)
        for (y in 0 until h) for (x in 0 until w) px[y * w + x] = if (m.get(x, y)) Color.BLACK else Color.WHITE
        return Bitmap.createBitmap(px, w, h, Bitmap.Config.ARGB_8888)
    }

    fun ean13Check(d12: String): Char {
        val s = d12.mapIndexed { i, c -> (c - '0') * (if (i % 2 == 0) 1 else 3) }.sum()
        return ('0' + (10 - s % 10) % 10)
    }

    fun wifi(ssid: String, pass: String): String {
        fun esc(s: String) = s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace(":", "\\:").replace("\"", "\\\"")
        return "WIFI:T:${if (pass.isEmpty()) "nopass" else "WPA"};S:${esc(ssid)};P:${esc(pass)};;"
    }

    fun vcard(p: Map<String, String>): String = buildString {
        append("BEGIN:VCARD\nVERSION:3.0\n")
        p["ФИО"]?.takeIf { it.isNotBlank() }?.let { append("FN:$it\nN:${it.split(' ').let { w -> (w.firstOrNull() ?: "") + ";" + w.drop(1).joinToString(" ") }}\n") }
        p["Компания"]?.takeIf { it.isNotBlank() }?.let { append("ORG:$it\n") }
        p["Должность"]?.takeIf { it.isNotBlank() }?.let { append("TITLE:$it\n") }
        p["Телефон"]?.takeIf { it.isNotBlank() }?.let { append("TEL:$it\n") }
        p["Email"]?.takeIf { it.isNotBlank() }?.let { append("EMAIL:$it\n") }
        p["Сайт"]?.takeIf { it.isNotBlank() }?.let { append("URL:$it\n") }
        append("END:VCARD")
    }

    /** Найти все коды на картинке. */
    fun decode(b: Bitmap): List<Result> {
        val w = b.width; val h = b.height
        val px = IntArray(w * h); b.getPixels(px, 0, w, 0, 0, w, h)
        val src = RGBLuminanceSource(w, h, px)
        val hints = mapOf(DecodeHintType.TRY_HARDER to true, DecodeHintType.CHARACTER_SET to "UTF-8")
        val reader = MultiFormatReader().apply { setHints(hints) }
        return try {
            GenericMultipleBarcodeReader(reader).decodeMultiple(BinaryBitmap(HybridBinarizer(src)), hints).toList()
        } catch (e: Exception) {
            runCatching { listOf(reader.decodeWithState(BinaryBitmap(HybridBinarizer(src.invert())))) }.getOrDefault(emptyList())
        }
    }

    fun describe(r: Result): String {
        val t = r.text
        val kind = when {
            r.barcodeFormat != BarcodeFormat.QR_CODE -> "Штрихкод ${r.barcodeFormat.name.replace('_', '-')}"
            t.startsWith("http", true) -> "Ссылка"
            t.startsWith("WIFI:", true) -> "Wi-Fi"
            t.startsWith("BEGIN:VCARD", true) -> "Контакт"
            t.startsWith("ST00012") || t.startsWith("ST00011") -> "Платёжный QR"
            else -> "Текст"
        }
        return "$kind: $t"
    }
}
