package ru.officestudio.app.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Matrix
import android.graphics.PointF
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.FlashOff
import androidx.compose.material.icons.filled.FlashOn
import androidx.compose.material.icons.filled.PhotoLibrary
import androidx.compose.material.icons.filled.RotateRight
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import com.google.zxing.BinaryBitmap
import com.google.zxing.DecodeHintType
import com.google.zxing.MultiFormatReader
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.common.HybridBinarizer
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.officestudio.app.Files
import ru.officestudio.app.History
import ru.officestudio.app.Jobs
import ru.officestudio.app.engine.Images
import ru.officestudio.app.engine.Qr
import ru.officestudio.app.engine.Render
import ru.officestudio.app.engine.ScanProc
import ru.officestudio.core.Catalog
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.Executors
import kotlin.math.hypot
import kotlin.math.min

private val FILTERS = listOf("Документ", "Ч/б", "Цвет+", "Оригинал")

@Composable
private fun CameraPermission(altTool: String, altLabel: String, content: @Composable () -> Unit) {
    val c = LocalContext.current
    var granted by remember { mutableStateOf(c.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) }
    val req = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    LaunchedEffect(Unit) { if (!granted) req.launch(Manifest.permission.CAMERA) }
    if (granted) content() else Column(Modifier.fillMaxSize()) {
        TopBar("Камера")
        Empty("📷", "Нужен доступ к камере", "Разрешите камеру, чтобы сканировать документы и QR-коды.")
        Button({ req.launch(Manifest.permission.CAMERA) }, Modifier.align(Alignment.CenterHorizontally)) { Text("Разрешить") }
        // без камеры — то же самое по готовым фото
        androidx.compose.material3.TextButton({ Nav.replace(Screen.Tool(altTool)) }, Modifier.align(Alignment.CenterHorizontally).padding(top = 8.dp)) { Text(altLabel) }
    }
}

@Composable
fun ScannerScreen() {
    val c = LocalContext.current
    val scope = rememberCoroutineScope()
    val pages = remember { mutableStateListOf<Bitmap>() }
    var raw by remember { mutableStateOf<Bitmap?>(null) }
    var busy by remember { mutableStateOf(false) }
    var review by remember { mutableStateOf(false) }
    val gallery = rememberFilePicker { fs -> scope.launch { fs.firstOrNull()?.let { f -> raw = withContext(Dispatchers.IO) { Images.load(f, 3000) } } } }

    fun finish(kind: String) {
        if (pages.isEmpty()) return
        busy = true
        scope.launch {
            val stamp = SimpleDateFormat("yyyy-MM-dd HH.mm", Locale.US).format(Date())
            val dir = withContext(Dispatchers.IO) { Files.newOutDir(c, "scanner") }
            val jpgs = withContext(Dispatchers.IO) { pages.mapIndexed { i, b -> Files.unique(dir, "Скан $stamp — стр. ${i + 1}", "jpg").also { Images.save(b, it, 88) } } }
            when (kind) {
                "pdf" -> {
                    val pdf = withContext(Dispatchers.IO) { Files.unique(dir, "Скан $stamp", "pdf").also { Render.imagesToPdf(jpgs, it, byImage = false, margin = 0) } }
                    jpgs.forEach { it.delete() }
                    History.addFile(c, "scanner", pdf)
                    busy = false; Nav.replace(Screen.Result(null, "Скан готов", listOf(pdf), "Страниц: ${pages.size}", "scanner"))
                }
                "ocr" -> { busy = false; Nav.replace(Screen.Tool("ocr", jpgs, mapOf("format" to "DOCX"), autoRun = true)) }
                "ocrpdf" -> { busy = false; Nav.replace(Screen.Tool("ocr", jpgs, mapOf("format" to "PDF с поиском"), autoRun = true)) }
                else -> { jpgs.forEach { History.addFile(c, "scanner", it) }; busy = false; Nav.replace(Screen.Result(null, "Скан готов", jpgs, "", "scanner")) }
            }
        }
    }

    CameraPermission("images_to_pdf", "Без камеры: выбрать фото из галереи") {
        val r = raw
        when {
            r != null -> CropView(r, onCancel = { raw = null }) { out -> pages += out; raw = null }
            review -> Column(Modifier.fillMaxSize()) {
                TopBar("Страницы · ${pages.size}", "Нажмите на страницу, чтобы убрать её", onBack = { review = false })
                LazyVerticalGrid(GridCells.Fixed(3), Modifier.weight(1f), contentPadding = PaddingValues(12.dp), horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    itemsIndexed(pages.toList()) { i, b ->
                        Box(Modifier.clip(RoundedCornerShape(12.dp)).clickable { pages.removeAt(i) }) {
                            Image(b.asImageBitmap(), null, Modifier.fillMaxWidth().height(150.dp), contentScale = ContentScale.Crop)
                            Text("${i + 1}", color = Color.White, modifier = Modifier.align(Alignment.BottomStart).background(Color.Black.copy(alpha = 0.5f)).padding(horizontal = 6.dp))
                        }
                    }
                }
                ScanActions(busy, { finish(it) })
            }
            else -> Box(Modifier.fillMaxSize().background(Color.Black)) {
                CameraCapture(onShot = { b -> raw = b }, busy = busy)
                Row(Modifier.align(Alignment.TopStart).statusBarsPadding().padding(8.dp)) {
                    IconButton({ Nav.back() }, Modifier.clip(CircleShape).background(Color.Black.copy(alpha = 0.4f))) { Icon(Icons.Default.Close, "Закрыть", tint = Color.White) }
                }
                Column(Modifier.align(Alignment.BottomCenter).fillMaxWidth().navigationBarsPadding().padding(bottom = 24.dp)) {
                    if (pages.isNotEmpty()) LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(bottom = 12.dp)) {
                        itemsIndexed(pages.toList()) { _, b -> Image(b.asImageBitmap(), null, Modifier.size(54.dp, 72.dp).clip(RoundedCornerShape(8.dp)).border(1.dp, Color.White, RoundedCornerShape(8.dp)).clickable { review = true }, contentScale = ContentScale.Crop) }
                    }
                    Row(Modifier.fillMaxWidth().padding(horizontal = 24.dp), verticalAlignment = Alignment.CenterVertically) {
                        IconButton({ gallery(arrayOf("image/*")) }, Modifier.size(52.dp).clip(CircleShape).background(Color.White.copy(alpha = 0.18f))) { Icon(Icons.Default.PhotoLibrary, "Из галереи", tint = Color.White) }
                        Spacer(Modifier.weight(1f))
                        Spacer(Modifier.size(78.dp))   // место под кнопку съёмки (в CameraCapture)
                        Spacer(Modifier.weight(1f))
                        if (pages.isNotEmpty()) ExtendedFloatingActionButton(onClick = { review = true }, containerColor = MaterialTheme.colorScheme.primary, contentColor = MaterialTheme.colorScheme.onPrimary,
                            shape = RoundedCornerShape(18.dp), icon = { Icon(Icons.Default.Check, null) }, text = { Text("${pages.size}") })
                        else Spacer(Modifier.size(52.dp))
                    }
                }
            }
        }
    }
}

@Composable
private fun ScanActions(busy: Boolean, onDo: (String) -> Unit) {
    Column(Modifier.fillMaxWidth().navigationBarsPadding().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (busy) Row(verticalAlignment = Alignment.CenterVertically) { CircularProgressIndicator(Modifier.size(22.dp)); Text("  Сохраняю…") }
        GradientButton("Сохранить PDF", Modifier.fillMaxWidth(), enabled = !busy) { onDo("pdf") }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton({ onDo("ocr") }, Modifier.weight(1f), enabled = !busy, shape = RoundedCornerShape(14.dp)) { Text("Текст в Word") }
            FilledTonalButton({ onDo("ocrpdf") }, Modifier.weight(1f), enabled = !busy, shape = RoundedCornerShape(14.dp)) { Text("PDF с поиском") }
            FilledTonalButton({ onDo("jpg") }, Modifier.weight(1f), enabled = !busy, shape = RoundedCornerShape(14.dp)) { Text("Картинки") }
        }
    }
}

@Composable
private fun CameraCapture(onShot: (Bitmap) -> Unit, busy: Boolean) {
    val c = LocalContext.current
    val owner = LocalLifecycleOwner.current
    var capture by remember { mutableStateOf<ImageCapture?>(null) }
    var flash by remember { mutableStateOf(false) }
    var shooting by remember { mutableStateOf(false) }
    val exec = remember { Executors.newSingleThreadExecutor() }
    DisposableEffect(Unit) { onDispose { exec.shutdown() } }
    Box(Modifier.fillMaxSize()) {
        AndroidView(factory = { ctx ->
            val pv = PreviewView(ctx).apply { scaleType = PreviewView.ScaleType.FIT_CENTER }
            val fut = ProcessCameraProvider.getInstance(ctx)
            fut.addListener({
                runCatching {
                    val prov = fut.get()
                    val prev = Preview.Builder().build().also { it.surfaceProvider = pv.surfaceProvider }
                    val cap = ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY).build()
                    prov.unbindAll()
                    prov.bindToLifecycle(owner, CameraSelector.DEFAULT_BACK_CAMERA, prev, cap)
                    capture = cap
                }.onFailure { toast(ctx, "Камера недоступна: ${it.message}") }
            }, ContextCompat.getMainExecutor(ctx))
            pv
        }, modifier = Modifier.fillMaxSize())
        Column(Modifier.align(Alignment.TopEnd).statusBarsPadding().padding(8.dp)) {
            IconButton({ flash = !flash; capture?.flashMode = if (flash) ImageCapture.FLASH_MODE_ON else ImageCapture.FLASH_MODE_OFF },
                Modifier.clip(CircleShape).background(Color.Black.copy(alpha = 0.4f))) { Icon(if (flash) Icons.Default.FlashOn else Icons.Default.FlashOff, "Вспышка", tint = Color.White) }
        }
        // кнопка съёмки
        Box(Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(bottom = 24.dp).size(78.dp).clip(CircleShape).background(Color.White.copy(alpha = 0.3f))
            .clickable(enabled = !shooting && !busy) {
                val cap = capture ?: return@clickable
                shooting = true
                cap.takePicture(exec, object : ImageCapture.OnImageCapturedCallback() {
                    override fun onCaptureSuccess(image: ImageProxy) {
                        val rot = image.imageInfo.rotationDegrees
                        var b = image.toBitmap()
                        image.close()
                        if (rot != 0) { val m = Matrix().apply { postRotate(rot.toFloat()) }; val r = Bitmap.createBitmap(b, 0, 0, b.width, b.height, m, true); if (r !== b) b.recycle(); b = r }
                        if (maxOf(b.width, b.height) > 3200) b = Images.scale(b, 3200f / maxOf(b.width, b.height))
                        ContextCompat.getMainExecutor(c).execute { shooting = false; onShot(b) }
                    }
                    override fun onError(exception: ImageCaptureException) { ContextCompat.getMainExecutor(c).execute { shooting = false; toast(c, "Не удалось снять: ${exception.message}") } }
                })
            }, contentAlignment = Alignment.Center) {
            Box(Modifier.size(62.dp).clip(CircleShape).background(if (shooting) Color.Gray else Color.White))
        }
    }
}

/** Подгонка углов листа + фильтр. */
@Composable
private fun CropView(src: Bitmap, onCancel: () -> Unit, onDone: (Bitmap) -> Unit) {
    val scope = rememberCoroutineScope()
    var bmp by remember { mutableStateOf(src) }
    val corners = remember { mutableStateListOf<PointF>() }
    var filter by remember { mutableStateOf("Документ") }
    var working by remember { mutableStateOf(false) }
    LaunchedEffect(bmp) { val d = withContext(Dispatchers.Default) { ScanProc.detect(bmp) }; corners.clear(); corners.addAll(d) }
    Column(Modifier.fillMaxSize().background(Color(0xFF0B1020))) {
        Row(Modifier.fillMaxWidth().statusBarsPadding().padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onCancel) { Icon(Icons.Default.Close, "Переснять", tint = Color.White) }
            Text("Подгоните углы листа", color = Color.White, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
            IconButton({ val m = Matrix().apply { postRotate(90f) }; bmp = Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, m, true) }) { Icon(Icons.Default.RotateRight, "Повернуть", tint = Color.White) }
        }
        BoxWithConstraints(Modifier.weight(1f).fillMaxWidth().padding(16.dp), contentAlignment = Alignment.Center) {
            val density = LocalDensity.current
            val maxW = with(density) { maxWidth.toPx() }; val maxH = with(density) { maxHeight.toPx() }
            val k = min(maxW / bmp.width, maxH / bmp.height)
            val vw = bmp.width * k; val vh = bmp.height * k
            Box(Modifier.size(with(density) { vw.toDp() }, with(density) { vh.toDp() })) {
                Image(bmp.asImageBitmap(), null, Modifier.fillMaxSize())
                var drag by remember { mutableStateOf(-1) }
                Canvas(Modifier.fillMaxSize().pointerInput(bmp) {
                    detectDragGestures(onDragStart = { o ->
                        drag = corners.indices.minByOrNull { i -> hypot(corners[i].x * k - o.x, corners[i].y * k - o.y) } ?: -1
                    }, onDragEnd = { drag = -1 }) { ch, d ->
                        ch.consume()
                        if (drag >= 0) { val p = corners[drag]; corners[drag] = PointF((p.x + d.x / k).coerceIn(0f, bmp.width.toFloat()), (p.y + d.y / k).coerceIn(0f, bmp.height.toFloat())) }
                    }
                }) {
                    if (corners.size == 4) {
                        val pts = corners.map { Offset(it.x * k, it.y * k) }
                        val path = Path().apply { moveTo(pts[0].x, pts[0].y); pts.drop(1).forEach { lineTo(it.x, it.y) }; close() }
                        drawPath(path, Palette.Indigo.copy(alpha = 0.18f))
                        drawPath(path, Palette.Indigo, style = Stroke(3.dp.toPx()))
                        pts.forEachIndexed { i, p -> drawCircle(Color.White, 14.dp.toPx(), p); drawCircle(if (i == drag) Palette.Violet else Palette.Indigo, 10.dp.toPx(), p) }
                    }
                }
            }
        }
        LazyRow(contentPadding = PaddingValues(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            itemsIndexed(FILTERS) { _, f -> FilterChip(filter == f, { filter = f }, { Text(f) }, shape = RoundedCornerShape(12.dp)) }
        }
        Row(Modifier.fillMaxWidth().navigationBarsPadding().padding(16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            FilledTonalButton({ corners.clear(); corners.addAll(ScanProc.inset(bmp)) }, shape = RoundedCornerShape(14.dp)) { Text("Весь кадр") }
            GradientButton(if (working) "Обрабатываю…" else "Готово", Modifier.weight(1f), enabled = !working && corners.size == 4) {
                working = true
                scope.launch {
                    val out = withContext(Dispatchers.Default) { val w = ScanProc.warp(bmp, corners.toList()); ScanProc.filter(w, filter).also { if (it !== w) w.recycle() } }
                    working = false; onDone(out)
                }
            }
        }
    }
}

/** Сканирование QR и штрихкодов камерой. */
@Composable
fun QrScanScreen() {
    val c = LocalContext.current
    val owner = LocalLifecycleOwner.current
    var result by remember { mutableStateOf<com.google.zxing.Result?>(null) }
    val exec = remember { Executors.newSingleThreadExecutor() }
    DisposableEffect(Unit) { onDispose { exec.shutdown() } }
    CameraPermission("qr_read", "Без камеры: прочитать QR с картинки") {
        Box(Modifier.fillMaxSize().background(Color.Black)) {
            AndroidView(factory = { ctx ->
                val pv = PreviewView(ctx)
                val fut = ProcessCameraProvider.getInstance(ctx)
                fut.addListener({
                    runCatching {
                        val prov = fut.get()
                        val prev = Preview.Builder().build().also { it.surfaceProvider = pv.surfaceProvider }
                        val reader = MultiFormatReader().apply { setHints(mapOf(DecodeHintType.TRY_HARDER to true)) }
                        val an = ImageAnalysis.Builder().setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
                        an.setAnalyzer(exec) { img ->
                            try {
                                if (result == null) {
                                    val plane = img.planes[0]; val buf = plane.buffer; val data = ByteArray(buf.remaining()); buf.get(data)
                                    val src = PlanarYUVLuminanceSource(data, plane.rowStride, img.height, 0, 0, img.width, img.height, false)
                                    val r = runCatching { reader.decodeWithState(BinaryBitmap(HybridBinarizer(src))) }.getOrNull()
                                    if (r != null) ContextCompat.getMainExecutor(ctx).execute { if (result == null) result = r }
                                }
                            } finally { img.close() }
                        }
                        prov.unbindAll(); prov.bindToLifecycle(owner, CameraSelector.DEFAULT_BACK_CAMERA, prev, an)
                    }.onFailure { toast(ctx, "Камера недоступна") }
                }, ContextCompat.getMainExecutor(ctx))
                pv
            }, Modifier.fillMaxSize())
            Box(Modifier.align(Alignment.Center).size(250.dp).border(3.dp, Color.White.copy(alpha = 0.9f), RoundedCornerShape(28.dp)))
            Text("Наведите камеру на QR-код или штрихкод", color = Color.White, modifier = Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(40.dp))
            IconButton({ Nav.back() }, Modifier.statusBarsPadding().padding(8.dp).clip(CircleShape).background(Color.Black.copy(alpha = 0.4f))) { Icon(Icons.Default.Close, "Закрыть", tint = Color.White) }
        }
    }
    val r = result
    if (r != null) ModalBottomSheet(onDismissRequest = { result = null }) {
        Column(Modifier.fillMaxWidth().padding(20.dp).navigationBarsPadding(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(Qr.describe(r).substringBefore(':'), style = MaterialTheme.typography.titleLarge)
            androidx.compose.foundation.text.selection.SelectionContainer { Text(r.text, style = MaterialTheme.typography.bodyLarge) }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                FilledTonalButton({ copyText(c, r.text) }, shape = RoundedCornerShape(14.dp)) { Text("Копировать") }
                if (r.text.startsWith("http", true)) GradientButton("Открыть ссылку") { runCatching { c.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(r.text)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } }
                if (r.text.startsWith("WIFI:", true)) Regex("P:((?:\\\\.|[^;])*)").find(r.text)?.groupValues?.get(1)?.let { pw -> FilledTonalButton({ copyText(c, pw.replace("\\", "")) }, shape = RoundedCornerShape(14.dp)) { Text("Пароль Wi-Fi") } }
            }
            FilledTonalButton({ result = null }, Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) { Text("Сканировать ещё") }
        }
    }
}
