package ru.officestudio.app.engine

import android.content.Context
import android.graphics.Bitmap
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.effect.Presentation
import androidx.media3.transformer.Composition
import androidx.media3.transformer.DefaultEncoderFactory
import androidx.media3.transformer.EditedMediaItem
import androidx.media3.transformer.Effects
import androidx.media3.transformer.ExportException
import androidx.media3.transformer.ExportResult
import androidx.media3.transformer.ProgressHolder
import androidx.media3.transformer.Transformer
import androidx.media3.transformer.VideoEncoderSettings
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import java.io.BufferedOutputStream
import java.io.File
import java.io.OutputStream
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

object Media {
    fun durationMs(f: File): Long = runCatching {
        MediaMetadataRetriever().let { r -> try { r.setDataSource(f.path); r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLong() ?: 0L } finally { r.release() } }
    }.getOrDefault(0L)

    fun hasVideo(f: File): Boolean = runCatching {
        val ex = MediaExtractor(); ex.setDataSource(f.path)
        val v = (0 until ex.trackCount).any { ex.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("video/") == true }
        ex.release(); v
    }.getOrDefault(false)

    fun hasAudio(f: File): Boolean = runCatching {
        val ex = MediaExtractor(); ex.setDataSource(f.path)
        val a = (0 until ex.trackCount).any { ex.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("audio/") == true }
        ex.release(); a
    }.getOrDefault(true)

    /** «мм:сс», «чч:мм:сс» или секунды → мс */
    fun parseTime(s: String): Long? {
        val p = s.trim().replace(',', '.').split(':').map { it.trim() }
        if (p.isEmpty() || p.any { it.isEmpty() }) return null
        return runCatching {
            when (p.size) {
                1 -> (p[0].toDouble() * 1000).toLong()
                2 -> ((p[0].toLong() * 60 + p[1].toDouble()) * 1000).toLong()
                else -> ((p[0].toLong() * 3600 + p[1].toLong() * 60 + p[2].toDouble()) * 1000).toLong()
            }
        }.getOrNull()
    }

    /** Перекодирование через Media3 Transformer: формат, размер, битрейт, обрезка, только звук. */
    suspend fun transform(
        c: Context, input: File, out: File, startMs: Long? = null, endMs: Long? = null, audioOnly: Boolean = false,
        height: Int? = null, bitrate: Int? = null, progress: (Float) -> Unit = {},
    ) = withContext(Dispatchers.Main) {
        val mb = MediaItem.Builder().setUri(Uri.fromFile(input))
        if (startMs != null || endMs != null) mb.setClippingConfiguration(
            MediaItem.ClippingConfiguration.Builder().setStartPositionMs(startMs ?: 0L).setEndPositionMs(endMs ?: C.TIME_END_OF_SOURCE).build())
        val effects = if (height != null && !audioOnly) Effects(emptyList(), listOf(Presentation.createForHeight(height))) else Effects.EMPTY
        val emi = EditedMediaItem.Builder(mb.build()).setRemoveVideo(audioOnly).setEffects(effects).build()
        val tb = Transformer.Builder(c).setAudioMimeType(MimeTypes.AUDIO_AAC)
        if (!audioOnly) tb.setVideoMimeType(MimeTypes.VIDEO_H264)
        if (bitrate != null && !audioOnly) tb.setEncoderFactory(DefaultEncoderFactory.Builder(c)
            .setRequestedVideoEncoderSettings(VideoEncoderSettings.Builder().setBitrate(bitrate).build()).build())
        suspendCancellableCoroutine<Unit> { cont ->
            val h = Handler(Looper.getMainLooper())
            val t = tb.addListener(object : Transformer.Listener {
                override fun onCompleted(composition: Composition, exportResult: ExportResult) { if (cont.isActive) cont.resume(Unit) }
                override fun onError(composition: Composition, exportResult: ExportResult, exportException: ExportException) {
                    if (cont.isActive) cont.resumeWithException(ru.officestudio.app.ToolError("Не получилось перекодировать: " + (exportException.message ?: exportException.errorCodeName)))
                }
            }).build()
            t.start(emi, out.path)
            val holder = ProgressHolder()
            val poll = object : Runnable {
                override fun run() {
                    if (!cont.isActive) return
                    if (t.getProgress(holder) == Transformer.PROGRESS_STATE_AVAILABLE) progress(holder.progress / 100f)
                    h.postDelayed(this, 400)
                }
            }
            h.post(poll)
            cont.invokeOnCancellation { h.post { runCatching { t.cancel() } } }
        }
    }

    /**
     * Декодировать звук в 16-битный PCM. rate=0 — как в файле; mono — смешать каналы.
     * callback(samples, count, позиция мс)
     */
    suspend fun decodePcm(f: File, rate: Int, mono: Boolean, startMs: Long = 0, endMs: Long = Long.MAX_VALUE,
                          onFormat: (Int, Int) -> Unit = { _, _ -> }, callback: (ShortArray, Int, Long) -> Unit) {
        val ex = MediaExtractor()
        ex.setDataSource(f.path)
        val track = (0 until ex.trackCount).firstOrNull { ex.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("audio/") == true }
            ?: run { ex.release(); throw ru.officestudio.app.ToolError("В файле нет звука") }
        ex.selectTrack(track)
        val fmt = ex.getTrackFormat(track)
        if (startMs > 0) ex.seekTo(startMs * 1000, MediaExtractor.SEEK_TO_PREVIOUS_SYNC)
        val codec = MediaCodec.createDecoderByType(fmt.getString(MediaFormat.KEY_MIME)!!)
        codec.configure(fmt, null, null, 0); codec.start()
        var ch = fmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
        var srcRate = fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE)
        var outRate = if (rate > 0) rate else srcRate
        var outCh = if (mono) 1 else ch
        var announced = false
        val info = MediaCodec.BufferInfo()
        var inDone = false; var outDone = false
        val out = ShortArray(16384); var n = 0
        var pos = 0.0          // дробная позиция в исходных кадрах для пересчёта частоты
        var prev = FloatArray(8); var havePrev = false
        var lastMs = 0L
        try {
            while (!outDone) {
                currentCoroutineContext().ensureActive()
                if (!inDone) {
                    val i = codec.dequeueInputBuffer(5000)
                    if (i >= 0) {
                        val buf = codec.getInputBuffer(i)!!
                        val sz = ex.readSampleData(buf, 0)
                        if (sz < 0 || ex.sampleTime / 1000 > endMs) { codec.queueInputBuffer(i, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM); inDone = true }
                        else { codec.queueInputBuffer(i, 0, sz, ex.sampleTime, 0); ex.advance() }
                    }
                }
                val o = codec.dequeueOutputBuffer(info, 5000)
                if (o == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    ch = codec.outputFormat.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
                    srcRate = codec.outputFormat.getInteger(MediaFormat.KEY_SAMPLE_RATE)
                    if (rate <= 0) outRate = srcRate
                    if (!mono) outCh = ch
                } else if (o >= 0) {
                    if (!announced) { onFormat(outRate, outCh); announced = true }
                    if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) outDone = true
                    val bb = codec.getOutputBuffer(o)!!.order(ByteOrder.LITTLE_ENDIAN)
                    bb.position(info.offset); bb.limit(info.offset + info.size)
                    val sb = bb.asShortBuffer()
                    val frames = sb.remaining() / ch
                    val step = srcRate.toDouble() / outRate
                    val cur = FloatArray(ch)
                    for (fr in 0 until frames) {
                        val tMs = info.presentationTimeUs / 1000 + fr * 1000L / srcRate
                        for (k in 0 until ch) cur[k] = sb.get(fr * ch + k).toFloat()
                        if (tMs < startMs) { System.arraycopy(cur, 0, prev, 0, ch); havePrev = true; continue }
                        if (tMs > endMs) { outDone = true; break }
                        // линейная интерполяция между прошлым и текущим кадром
                        while (pos <= 1.0) {
                            val a = pos.toFloat()
                            if (outCh == 1) {
                                var s = 0f; for (k in 0 until ch) s += (if (havePrev) prev[k] * (1 - a) + cur[k] * a else cur[k]); out[n++] = (s / ch).toInt().coerceIn(-32768, 32767).toShort()
                            } else for (k in 0 until ch) out[n++] = (if (havePrev) prev[k] * (1 - a) + cur[k] * a else cur[k]).toInt().coerceIn(-32768, 32767).toShort()
                            if (n >= out.size - 8) { callback(out, n, tMs - startMs); n = 0 }
                            pos += step
                        }
                        pos -= 1.0
                        System.arraycopy(cur, 0, prev, 0, ch); havePrev = true
                        lastMs = tMs - startMs
                    }
                    codec.releaseOutputBuffer(o, false)
                }
            }
            if (n > 0) callback(out, n, lastMs)
        } finally {
            runCatching { codec.stop() }; codec.release(); ex.release()
        }
    }

    class WavWriter(val f: File, val rate: Int, val ch: Int) : AutoCloseable {
        private val raf = RandomAccessFile(f, "rw")
        private var bytes = 0L
        private val buf = ByteBuffer.allocate(1 shl 16).order(ByteOrder.LITTLE_ENDIAN)
        init { raf.setLength(0); raf.write(ByteArray(44)) }
        fun write(s: ShortArray, n: Int) {
            var i = 0
            while (i < n) {
                buf.clear()
                val m = minOf(n - i, buf.capacity() / 2)
                for (k in 0 until m) buf.putShort(s[i + k])
                raf.write(buf.array(), 0, m * 2); bytes += m * 2; i += m
            }
        }
        fun writeBytes(b: ByteArray, off: Int, len: Int) { raf.write(b, off, len); bytes += len }
        override fun close() {
            val h = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
            h.put("RIFF".toByteArray()); h.putInt((36 + bytes).toInt()); h.put("WAVE".toByteArray())
            h.put("fmt ".toByteArray()); h.putInt(16); h.putShort(1); h.putShort(ch.toShort()); h.putInt(rate); h.putInt(rate * ch * 2)
            h.putShort((ch * 2).toShort()); h.putShort(16); h.put("data".toByteArray()); h.putInt(bytes.toInt())
            raf.seek(0); raf.write(h.array()); raf.close()
        }
    }

    suspend fun toWav(f: File, out: File, startMs: Long = 0, endMs: Long = Long.MAX_VALUE, progress: (Float) -> Unit = {}) {
        val dur = durationMs(f).coerceAtLeast(1)
        var w: WavWriter? = null
        try {
            decodePcm(f, 0, false, startMs, endMs, onFormat = { r, ch -> w = WavWriter(out, r, ch) }) { s, n, pos ->
                w?.write(s, n); progress(pos.toFloat() / (minOf(endMs, dur) - startMs).coerceAtLeast(1))
            }
        } finally { w?.close() }
    }

    /** Склеить WAV-файлы одного формата. */
    fun concatWav(parts: List<File>, out: File) {
        if (parts.isEmpty()) return
        val first = RandomAccessFile(parts[0], "r").use { r -> val h = ByteArray(44); r.readFully(h); h }
        val bb = ByteBuffer.wrap(first).order(ByteOrder.LITTLE_ENDIAN)
        val ch = bb.getShort(22).toInt(); val rate = bb.getInt(24)
        WavWriter(out, rate, ch).use { w ->
            for (p in parts) RandomAccessFile(p, "r").use { r ->
                // ищем блок data
                r.seek(12)
                val hdr = ByteArray(8)
                while (r.filePointer + 8 <= r.length()) {
                    r.readFully(hdr)
                    val id = String(hdr, 0, 4, Charsets.US_ASCII)
                    val len = ByteBuffer.wrap(hdr, 4, 4).order(ByteOrder.LITTLE_ENDIAN).int
                    if (id == "data") {
                        val buf = ByteArray(1 shl 16); var left = if (len <= 0) (r.length() - r.filePointer).toInt() else minOf(len.toLong(), r.length() - r.filePointer).toInt()
                        while (left > 0) { val k = r.read(buf, 0, minOf(buf.size, left)); if (k <= 0) break; w.writeBytes(buf, 0, k); left -= k }
                        break
                    } else r.seek(r.filePointer + len)
                }
            }
        }
    }

    // ───── GIF

    private val bayer = intArrayOf(0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)

    fun gif(video: File, out: File, fromMs: Long, sec: Int, maxSide: Int, fps: Int = 10, progress: (Float) -> Unit) {
        val r = MediaMetadataRetriever()
        try {
            r.setDataSource(video.path)
            val durMs = r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: throw ru.officestudio.app.ToolError("Не удалось прочитать видео")
            val from = fromMs.coerceIn(0, maxOf(0, durMs - 100))
            val len = minOf(sec * 1000L, durMs - from).coerceAtLeast(100)
            val n = (len * fps / 1000).toInt().coerceIn(1, 300)
            var enc: GifEncoder? = null
            BufferedOutputStream(out.outputStream(), 1 shl 16).use { os ->
                for (i in 0 until n) {
                    val tUs = (from + i * 1000L / fps) * 1000
                    val b = (if (Build.VERSION.SDK_INT >= 27) r.getScaledFrameAtTime(tUs, MediaMetadataRetriever.OPTION_CLOSEST, maxSide, maxSide)
                             else r.getFrameAtTime(tUs, MediaMetadataRetriever.OPTION_CLOSEST)) ?: continue
                    val k = minOf(1f, maxSide.toFloat() / maxOf(b.width, b.height))
                    val fr = if (k < 1f) Bitmap.createScaledBitmap(b, (b.width * k).toInt(), (b.height * k).toInt(), true) else b
                    if (enc == null) enc = GifEncoder(os, fr.width, fr.height, 100 / fps)
                    enc!!.frame(fr)
                    if (fr !== b) fr.recycle(); b.recycle()
                    progress((i + 1f) / n)
                }
                enc?.finish() ?: throw ru.officestudio.app.ToolError("Не удалось взять кадры из видео")
            }
        } finally { r.release() }
    }

    private class GifEncoder(val os: OutputStream, val w: Int, val h: Int, val delayCs: Int) {
        init {
            os.write("GIF89a".toByteArray()); short(w); short(h)
            os.write(0xF7); os.write(0); os.write(0)
            for (i in 0 until 256) {
                if (i < 252) { val rr = i / 42; val gg = (i / 6) % 7; val bb = i % 6; os.write(rr * 255 / 5); os.write(gg * 255 / 6); os.write(bb * 255 / 5) }
                else { os.write(0); os.write(0); os.write(0) }
            }
            os.write(byteArrayOf(0x21, 0xFF.toByte(), 0x0B)); os.write("NETSCAPE2.0".toByteArray()); os.write(byteArrayOf(3, 1, 0, 0, 0))
        }
        fun short(v: Int) { os.write(v and 0xFF); os.write((v shr 8) and 0xFF) }
        fun frame(b: Bitmap) {
            val px = IntArray(w * h)
            b.getPixels(px, 0, w, 0, 0, minOf(w, b.width), minOf(h, b.height))
            val idx = ByteArray(w * h)
            for (y in 0 until h) for (x in 0 until w) {
                val p = px[y * w + x]
                val d = (bayer[(y and 3) * 4 + (x and 3)] - 7.5f) / 16f
                val rr = (((p shr 16) and 0xFF) / 255f * 5 + d).toInt().coerceIn(0, 5)
                val gg = (((p shr 8) and 0xFF) / 255f * 6 + d).toInt().coerceIn(0, 6)
                val bb = ((p and 0xFF) / 255f * 5 + d).toInt().coerceIn(0, 5)
                idx[y * w + x] = (rr * 42 + gg * 6 + bb).toByte()
            }
            os.write(byteArrayOf(0x21, 0xF9.toByte(), 4, 0)); short(delayCs.coerceAtLeast(2)); os.write(0); os.write(0)
            os.write(0x2C); short(0); short(0); short(w); short(h); os.write(0)
            lzw(idx)
        }
        fun lzw(data: ByteArray) {
            val minCode = 8
            os.write(minCode)
            val clear = 1 shl minCode; val eoi = clear + 1
            val block = ByteArray(255); var blen = 0
            var acc = 0; var nbits = 0
            fun flushBlock() { if (blen > 0) { os.write(blen); os.write(block, 0, blen); blen = 0 } }
            fun out(code: Int, size: Int) {
                acc = acc or (code shl nbits); nbits += size
                while (nbits >= 8) { block[blen++] = (acc and 0xFF).toByte(); acc = acc ushr 8; nbits -= 8; if (blen == 255) flushBlock() }
            }
            val dict = HashMap<Int, Int>(8192)
            var next = eoi + 1; var size = minCode + 1
            out(clear, size)
            var prefix = data[0].toInt() and 0xFF
            for (i in 1 until data.size) {
                val cc = data[i].toInt() and 0xFF
                val key = (prefix shl 8) or cc
                val found = dict[key]
                if (found != null) { prefix = found; continue }
                out(prefix, size)
                if (next < 4096) { dict[key] = next++; if (next > (1 shl size) && size < 12) size++ }
                else { out(clear, size); dict.clear(); next = eoi + 1; size = minCode + 1 }
                prefix = cc
            }
            out(prefix, size); out(eoi, size)
            if (nbits > 0) { block[blen++] = (acc and 0xFF).toByte(); if (blen == 255) flushBlock() }
            flushBlock(); os.write(0)
        }
        fun finish() { os.write(0x3B) }
    }
}
