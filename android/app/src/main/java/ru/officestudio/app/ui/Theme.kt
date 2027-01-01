package ru.officestudio.app.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import ru.officestudio.app.Prefs

object Palette {
    val Indigo = Color(0xFF6366F1)
    val Violet = Color(0xFFA855F7)
    val Cyan = Color(0xFF06B6D4)
    val Green = Color(0xFF10B981)
    val Amber = Color(0xFFF59E0B)
    val Red = Color(0xFFEF4444)
    val accent = Brush.linearGradient(listOf(Indigo, Violet))
    val accent3 = Brush.linearGradient(listOf(Indigo, Violet, Cyan))
}

object ThemeState { val mode = mutableStateOf(Prefs.theme) }

private val Light = lightColorScheme(
    primary = Color(0xFF4F46E5), onPrimary = Color.White, primaryContainer = Color(0xFFE0E7FF), onPrimaryContainer = Color(0xFF1E1B4B),
    secondary = Color(0xFF0891B2), onSecondary = Color.White, secondaryContainer = Color(0xFFCFFAFE), onSecondaryContainer = Color(0xFF083344),
    tertiary = Color(0xFF9333EA), tertiaryContainer = Color(0xFFF3E8FF),
    background = Color(0xFFF4F6FB), onBackground = Color(0xFF0F172A),
    surface = Color(0xFFFFFFFF), onSurface = Color(0xFF0F172A), surfaceVariant = Color(0xFFEEF1F7), onSurfaceVariant = Color(0xFF475569),
    surfaceContainer = Color(0xFFF1F4FA), surfaceContainerHigh = Color(0xFFE9EDF5), surfaceContainerLow = Color(0xFFF8FAFD),
    outline = Color(0xFFCBD5E1), outlineVariant = Color(0xFFE2E8F0), error = Color(0xFFDC2626),
)

private val Dark = darkColorScheme(
    primary = Color(0xFFA5B4FC), onPrimary = Color(0xFF1E1B4B), primaryContainer = Color(0xFF312E81), onPrimaryContainer = Color(0xFFE0E7FF),
    secondary = Color(0xFF67E8F9), onSecondary = Color(0xFF083344), secondaryContainer = Color(0xFF155E75), onSecondaryContainer = Color(0xFFCFFAFE),
    tertiary = Color(0xFFD8B4FE), tertiaryContainer = Color(0xFF581C87),
    background = Color(0xFF080C18), onBackground = Color(0xFFE2E8F0),
    surface = Color(0xFF111827), onSurface = Color(0xFFE5E7EB), surfaceVariant = Color(0xFF1E293B), onSurfaceVariant = Color(0xFF94A3B8),
    surfaceContainer = Color(0xFF151D2E), surfaceContainerHigh = Color(0xFF1C2538), surfaceContainerLow = Color(0xFF0F1626),
    outline = Color(0xFF334155), outlineVariant = Color(0xFF1F2A3D), error = Color(0xFFF87171),
)

@Composable
fun isDark(): Boolean = when (ThemeState.mode.value) { "dark" -> true; "light" -> false; else -> isSystemInDarkTheme() }

@Composable
fun OfficeTheme(content: @Composable () -> Unit) {
    val dark = isDark()
    val base = Typography()
    val t = Typography(
        headlineLarge = base.headlineLarge.copy(fontWeight = FontWeight.Bold, letterSpacing = (-0.5).sp),
        headlineMedium = base.headlineMedium.copy(fontWeight = FontWeight.Bold, letterSpacing = (-0.3).sp),
        headlineSmall = base.headlineSmall.copy(fontWeight = FontWeight.SemiBold),
        titleLarge = base.titleLarge.copy(fontWeight = FontWeight.SemiBold),
        titleMedium = base.titleMedium.copy(fontWeight = FontWeight.SemiBold),
        labelLarge = base.labelLarge.copy(fontWeight = FontWeight.SemiBold),
    )
    MaterialTheme(colorScheme = if (dark) Dark else Light, typography = t, content = content)
}

val Mono = TextStyle(fontSize = 13.sp)
