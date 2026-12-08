package com.acechess.viethoa.ui.screens

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.util.Log
import android.view.View
import android.view.ViewGroup
import android.webkit.ConsoleMessage
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ChatBubble
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.acechess.viethoa.R
import com.acechess.viethoa.core.bridge.WebAppInterface
import com.acechess.viethoa.core.bubble.OverlayPermissionHelper
import com.acechess.viethoa.core.preferences.AppPreferences
import com.acechess.viethoa.core.web.WebConstants
import com.acechess.viethoa.service.bubble.FloatingBubbleService
import com.acechess.viethoa.ui.theme.DarkBackground
import com.acechess.viethoa.ui.theme.DarkSurface
import com.acechess.viethoa.ui.theme.DarkSurfaceVariant
import com.acechess.viethoa.ui.theme.EmeraldSuccess
import com.acechess.viethoa.ui.theme.GoldPrimary
import com.acechess.viethoa.ui.theme.TextPrimary
import com.acechess.viethoa.ui.theme.TextSecondary

private const val TAG = "HandbookScreen"

@Composable
fun HandbookScreen(
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    var currentLang by remember { mutableStateOf(AppPreferences.getLanguage(context)) }
    val initialUrl = remember { WebConstants.buildWikiUrl("/", currentLang) }
    val isEn = currentLang == AppPreferences.LANG_EN

    var webViewRef by remember { mutableStateOf<WebView?>(null) }
    var canGoBack by remember { mutableStateOf(false) }
    var isLoading by remember { mutableStateOf(true) }
    var progress by remember { mutableIntStateOf(0) }
    var currentUrl by remember { mutableStateOf(initialUrl) }
    var isBubbleRunning by remember { mutableStateOf(FloatingBubbleService.isServiceRunning()) }

    var showPermissionDialog by remember { mutableStateOf(false) }
    var pendingBubbleAfterPermission by remember { mutableStateOf(false) }
    var showBubbleGuideDialog by remember { mutableStateOf(false) }
    var dontShowGuideAgain by remember { mutableStateOf(false) }

    fun startFloatingBubble() {
        val serviceIntent = Intent(context, FloatingBubbleService::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.startForegroundService(serviceIntent)
        } else {
            context.startService(serviceIntent)
        }
        isBubbleRunning = true
        if (AppPreferences.shouldShowBubbleGuide(context)) {
            dontShowGuideAgain = false
            showBubbleGuideDialog = true
        }
    }

    fun switchLanguage(targetLang: String) {
        val normalized = AppPreferences.setLanguage(context, targetLang)
        if (normalized == currentLang) return
        currentLang = normalized

        webViewRef?.let { wv ->
            wv.evaluateJavascript("try{localStorage.setItem('acechess-lang','$normalized')}catch(e){}", null)
            wv.loadUrl(WebConstants.applyLanguageToUrl(wv.url ?: currentUrl, normalized))
        }

        if (FloatingBubbleService.isServiceRunning()) {
            val syncIntent = Intent(context, FloatingBubbleService::class.java).apply {
                action = FloatingBubbleService.ACTION_SYNC_LANGUAGE
                putExtra(FloatingBubbleService.EXTRA_LANGUAGE, normalized)
            }
            context.startService(syncIntent)
        }
    }

    // Bundle lưu trạng thái webView khi xoay màn hình
    val webViewStateBundle = rememberSaveable { Bundle() }

    // Tự động kiểm tra lại quyền Overlay khi người dùng quay về từ phần Cài đặt
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                isBubbleRunning = FloatingBubbleService.isServiceRunning()
                if (pendingBubbleAfterPermission && OverlayPermissionHelper.canDrawOverlays(context)) {
                    pendingBubbleAfterPermission = false
                    showPermissionDialog = false
                    if (!FloatingBubbleService.isServiceRunning()) {
                        startFloatingBubble()
                    }
                }
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
        }
    }

    // Xử lý nút Back của Android để lùi trang web trước
    BackHandler(enabled = canGoBack) {
        webViewRef?.let { wv ->
            if (wv.canGoBack()) {
                wv.goBack()
            }
        }
    }

    DisposableEffect(Unit) {
        onDispose {
            webViewRef?.saveState(webViewStateBundle)
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(DarkBackground)
    ) {
        // Top Toolbar Cẩm nang (Brand + VI/EN + Bubble + Reload)
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .background(DarkSurface)
                .padding(horizontal = 10.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text(
                text = "AceChess",
                style = MaterialTheme.typography.titleMedium,
                color = GoldPrimary,
                fontWeight = FontWeight.Bold,
                maxLines = 1
            )

            // Bộ chuyển ngôn ngữ nhanh VI | EN trên đầu app
            Surface(
                shape = RoundedCornerShape(8.dp),
                color = DarkSurfaceVariant,
                border = BorderStroke(1.dp, GoldPrimary.copy(alpha = 0.4f))
            ) {
                Row(
                    modifier = Modifier.padding(2.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    listOf("vi" to "VI", "en" to "EN").forEach { (code, label) ->
                        val selected = currentLang == code
                        Box(
                            modifier = Modifier
                                .clip(RoundedCornerShape(6.dp))
                                .background(if (selected) GoldPrimary else DarkSurfaceVariant)
                                .clickable { switchLanguage(code) }
                                .padding(horizontal = 8.dp, vertical = 4.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = label,
                                fontSize = 11.sp,
                                fontWeight = FontWeight.Bold,
                                color = if (selected) DarkBackground else TextSecondary
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.weight(1f))

            // Nút "Bật bong bóng" / "Tắt"
            Button(
                onClick = {
                    if (FloatingBubbleService.isServiceRunning()) {
                        context.stopService(Intent(context, FloatingBubbleService::class.java))
                        isBubbleRunning = false
                    } else if (!OverlayPermissionHelper.canDrawOverlays(context)) {
                        showPermissionDialog = true
                    } else {
                        startFloatingBubble()
                    }
                },
                shape = RoundedCornerShape(8.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = if (isBubbleRunning) EmeraldSuccess else DarkSurfaceVariant,
                    contentColor = if (isBubbleRunning) DarkBackground else GoldPrimary
                ),
                border = BorderStroke(1.dp, if (isBubbleRunning) EmeraldSuccess else GoldPrimary.copy(alpha = 0.6f)),
                contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
                modifier = Modifier.height(34.dp)
            ) {
                Icon(
                    imageVector = Icons.Default.ChatBubble,
                    contentDescription = null,
                    modifier = Modifier.size(13.dp)
                )
                Spacer(modifier = Modifier.width(4.dp))
                Text(
                    text = when {
                        isEn && isBubbleRunning -> "Bubble Off"
                        isEn -> "Bubble"
                        isBubbleRunning -> "Tắt bong bóng"
                        else -> "Bật bong bóng"
                    },
                    style = MaterialTheme.typography.labelSmall,
                    maxLines = 1
                )
            }

            IconButton(
                onClick = { webViewRef?.reload() },
                modifier = Modifier.size(34.dp)
            ) {
                Icon(
                    imageVector = Icons.Default.Refresh,
                    contentDescription = stringResource(R.string.handbook_reload),
                    tint = TextSecondary,
                    modifier = Modifier.size(18.dp)
                )
            }
        }

        // Thanh tiến trình tải trang (Loading Progress Bar)
        if (isLoading && progress < 100) {
            LinearProgressIndicator(
                progress = { progress / 100f },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(3.dp),
                color = GoldPrimary,
                trackColor = DarkSurface
            )
        }

        // Vùng chứa WebView
        Box(modifier = Modifier.fillMaxSize()) {
            AndroidView(
                factory = { ctx ->
                    createConfiguredWebView(
                        context = ctx,
                        initialUrl = initialUrl,
                        savedState = webViewStateBundle,
                        onProgressChanged = { newProgress ->
                            progress = newProgress
                            isLoading = newProgress < 100
                        },
                        onUrlChanged = { newUrl ->
                            currentUrl = newUrl
                        },
                        onNavigationStateChanged = { canBack ->
                            canGoBack = canBack
                        }
                    ).also { wv ->
                        webViewRef = wv
                    }
                },
                update = { wv ->
                    webViewRef = wv
                },
                modifier = Modifier.fillMaxSize()
            )

            if (isLoading && progress < 30) {
                Box(
                    modifier = Modifier.fillMaxSize(),
                    contentAlignment = Alignment.Center
                ) {
                    CircularProgressIndicator(color = GoldPrimary)
                }
            }
        }
    }

    if (showPermissionDialog) {
        AlertDialog(
            onDismissRequest = { showPermissionDialog = false },
            containerColor = DarkSurface,
            titleContentColor = GoldPrimary,
            textContentColor = TextPrimary,
            title = {
                Text(
                    text = if (isEn) "Grant Floating Bubble Permission" else "Hướng dẫn cấp quyền Bong bóng nổi",
                    fontWeight = FontWeight.Bold,
                    style = MaterialTheme.typography.titleMedium
                )
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        text = if (isEn) {
                            "On Android 13+, sideloaded apps may have overlay permission locked (\"Restricted setting\"). Follow these 2 steps:"
                        } else {
                            "Trên Android 13+, quyền hiển thị trên ứng dụng khác của file APK cài ngoài có thể bị khóa (\"Cài đặt bị hạn chế\"). Bạn làm theo 2 bước sau:"
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = TextSecondary
                    )
                    Text(
                        text = if (isEn) {
                            "Step 1: Tap \"Open App Info\" below -> tap the 3-dot menu (⋮) at top-right -> select \"Allow restricted settings\"."
                        } else {
                            "Bước 1: Nhấn \"Mở Thông tin ứng dụng\" -> bấm dấu 3 chấm (⋮) ở góc trên phải -> chọn \"Cho phép cài đặt bị hạn chế\"."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = TextPrimary
                    )
                    Text(
                        text = if (isEn) {
                            "Step 2: Come back or tap \"Grant Display Over Other Apps\" -> enable permission for AceChess Wiki, then return to the app."
                        } else {
                            "Bước 2: Quay lại -> nhấn \"Cấp quyền hiển thị trên ứng dụng khác\" -> bật cho phép AceChess Wiki rồi quay lại app."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = TextPrimary
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    Button(
                        onClick = {
                            pendingBubbleAfterPermission = true
                            OverlayPermissionHelper.openAppInfoSettings(context)
                        },
                        modifier = Modifier.fillMaxWidth(),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = GoldPrimary,
                            contentColor = DarkBackground
                        ),
                        shape = RoundedCornerShape(8.dp)
                    ) {
                        Text(
                            text = if (isEn) "1. Open App Info (Tap ⋮)" else "1. Mở Thông tin ứng dụng (Bấm ⋮)",
                            fontWeight = FontWeight.Bold
                        )
                    }
                    OutlinedButton(
                        onClick = {
                            pendingBubbleAfterPermission = true
                            OverlayPermissionHelper.openOverlaySettings(context)
                        },
                        modifier = Modifier.fillMaxWidth(),
                        border = BorderStroke(1.dp, GoldPrimary),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = GoldPrimary),
                        shape = RoundedCornerShape(8.dp)
                    ) {
                        Text(
                            text = if (isEn) "2. Display Over Other Apps" else "2. Cấp quyền Hiển thị trên app khác",
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                }
            },
            confirmButton = {},
            dismissButton = {
                TextButton(onClick = { showPermissionDialog = false }) {
                    Text(
                        text = if (isEn) "Close" else "Đóng",
                        color = TextSecondary
                    )
                }
            }
        )
    }

    if (showBubbleGuideDialog) {
        AlertDialog(
            onDismissRequest = {
                if (dontShowGuideAgain) {
                    AppPreferences.setShowBubbleGuide(context, false)
                }
                showBubbleGuideDialog = false
            },
            containerColor = DarkSurface,
            titleContentColor = GoldPrimary,
            textContentColor = TextPrimary,
            title = {
                Text(
                    text = if (isEn) "Floating Bubble Enabled!" else "Đã bật Bong bóng nổi!",
                    fontWeight = FontWeight.Bold,
                    style = MaterialTheme.typography.titleMedium
                )
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        text = if (isEn) {
                            "• Tap once: Open or hide the floating wiki window."
                        } else {
                            "• Chạm 1 lần: Mở hoặc ẩn nhanh cửa sổ Cẩm Nang."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = TextPrimary
                    )
                    Text(
                        text = if (isEn) {
                            "• Double-tap the bubble: Open the Dropdown Menu (Home + 5 wiki categories) to jump straight to any guide or lineup!"
                        } else {
                            "• Nhấn đúp bong bóng (2 lần nhanh): Hiện Menu Dropdown giống thanh trên (Trang chủ + 5 nhóm danh mục) để chọn trang cực nhanh!"
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = GoldPrimary,
                        fontWeight = FontWeight.SemiBold
                    )
                    Text(
                        text = if (isEn) {
                            "• Drag to the bottom trash icon: Turn off the floating bubble."
                        } else {
                            "• Kéo xuống đáy màn hình: Đưa vào thùng rác để tắt bong bóng."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = TextSecondary
                    )
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { dontShowGuideAgain = !dontShowGuideAgain }
                            .padding(top = 4.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Checkbox(
                            checked = dontShowGuideAgain,
                            onCheckedChange = { dontShowGuideAgain = it },
                            colors = CheckboxDefaults.colors(
                                checkedColor = GoldPrimary,
                                checkmarkColor = DarkBackground,
                                uncheckedColor = TextSecondary
                            )
                        )
                        Text(
                            text = if (isEn) "Don't show this guide again" else "Không hiện lại hướng dẫn này",
                            style = MaterialTheme.typography.bodySmall,
                            color = TextSecondary
                        )
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (dontShowGuideAgain) {
                            AppPreferences.setShowBubbleGuide(context, false)
                        }
                        showBubbleGuideDialog = false
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = GoldPrimary,
                        contentColor = DarkBackground
                    ),
                    shape = RoundedCornerShape(8.dp)
                ) {
                    Text(
                        text = if (isEn) "Got it" else "Đã hiểu",
                        fontWeight = FontWeight.Bold
                    )
                }
            }
        )
    }
}

@SuppressLint("SetJavaScriptEnabled")
private fun createConfiguredWebView(
    context: Context,
    initialUrl: String,
    savedState: Bundle,
    onProgressChanged: (Int) -> Unit,
    onUrlChanged: (String) -> Unit,
    onNavigationStateChanged: (Boolean) -> Unit
): WebView {
    return WebView(context).apply {
        layoutParams = ViewGroup.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT,
            ViewGroup.LayoutParams.MATCH_PARENT
        )

        // Tối ưu hoá chống crash: Nếu chạy trên giả lập hoặc môi trường x86, dùng Software layer
        val isEmulator = Build.FINGERPRINT.startsWith("generic") ||
                Build.FINGERPRINT.startsWith("unknown") ||
                Build.MODEL.contains("google_sdk") ||
                Build.MODEL.contains("Emulator") ||
                Build.MODEL.contains("Android SDK built for x86") ||
                Build.HARDWARE.contains("goldfish") ||
                Build.HARDWARE.contains("ranchu")

        if (isEmulator) {
            setLayerType(View.LAYER_TYPE_SOFTWARE, null)
        } else {
            setLayerType(View.LAYER_TYPE_HARDWARE, null)
        }
        scrollBarStyle = View.SCROLLBARS_INSIDE_OVERLAY
        isVerticalScrollBarEnabled = true

        settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            databaseEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            allowFileAccessFromFileURLs = false
            allowUniversalAccessFromFileURLs = false
            loadWithOverviewMode = true
            useWideViewPort = true
            setSupportZoom(true)
            builtInZoomControls = false
            displayZoomControls = false
            cacheMode = WebSettings.LOAD_DEFAULT
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            userAgentString = "$userAgentString ${WebConstants.USER_AGENT_SUFFIX}"
        }

        // Cầu nối Web-Native an toàn
        val bridge = WebAppInterface(
            context = context,
            getCurrentUrl = { url }
        )
        addJavascriptInterface(bridge, "AceChess")
        addJavascriptInterface(bridge, "AndroidBridge")

        webChromeClient = object : WebChromeClient() {
            override fun onProgressChanged(view: WebView?, newProgress: Int) {
                onProgressChanged(newProgress)
            }

            override fun onConsoleMessage(cm: ConsoleMessage?): Boolean {
                if (cm != null) {
                    Log.d("HandbookConsole", "${cm.message()} (${cm.sourceId()}:${cm.lineNumber()})")
                }
                return true
            }
        }

        webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                val urlString = request?.url?.toString() ?: return false

                // Kiểm tra tên miền thuộc Allowlist
                if (WebConstants.isAllowedUrl(urlString)) {
                    return false // Cho phép nạp trong WebView
                }

                // Nếu ngoài Allowlist -> Mở bằng trình duyệt ngoài
                Log.i(TAG, "URL ngoài allowlist, mở trình duyệt ngoài: $urlString")
                try {
                    val intent = Intent(Intent.ACTION_VIEW, request.url).apply {
                        flags = Intent.FLAG_ACTIVITY_NEW_TASK
                    }
                    context.startActivity(intent)
                } catch (e: Exception) {
                    Log.e(TAG, "Cannot launch external browser for $urlString", e)
                }
                return true
            }

            override fun onPageStarted(view: WebView?, url: String?, favicon: Bitmap?) {
                url?.let { onUrlChanged(it) }
                onNavigationStateChanged(view?.canGoBack() == true)
            }

            override fun onPageFinished(view: WebView?, url: String?) {
                url?.let { onUrlChanged(it) }
                onNavigationStateChanged(view?.canGoBack() == true)
            }

            override fun onRenderProcessGone(view: WebView?, detail: RenderProcessGoneDetail?): Boolean {
                val didCrash = detail?.didCrash() ?: false
                Log.w(TAG, "WebView render process gone! didCrash=$didCrash")
                // Tự phục hồi: giải phóng layer và nạp lại trang chủ an toàn
                view?.let { wv ->
                    wv.setLayerType(View.LAYER_TYPE_SOFTWARE, null)
                    wv.post {
                        wv.loadUrl(WebConstants.DEFAULT_WEB_URL)
                    }
                }
                // Trả về true để hệ thống không tiêu diệt tiến trình host ứng dụng
                return true
            }
        }

        // Khôi phục trạng thái nếu có
        if (!savedState.isEmpty) {
            restoreState(savedState)
        } else {
            loadUrl(initialUrl)
        }
    }
}
