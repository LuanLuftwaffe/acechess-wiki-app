package com.acechess.viethoa.service.bubble

import android.animation.ValueAnimator
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.text.TextUtils
import android.util.DisplayMetrics
import android.util.Log
import android.util.TypedValue
import android.view.Gravity
import android.view.LayoutInflater
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowManager
import android.view.animation.DecelerateInterpolator
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.TextView
import android.widget.Toast
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.acechess.viethoa.MainActivity
import com.acechess.viethoa.R
import com.acechess.viethoa.core.preferences.AppPreferences
import com.acechess.viethoa.core.web.WebConstants
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

class FloatingBubbleService : Service() {

    companion object {
        private const val TAG = "FloatingBubbleService"
        private const val CHANNEL_ID = "acechess_bubble_channel"
        private const val NOTIF_ID = 2026
        private const val DOUBLE_TAP_TIMEOUT_MS = 260L

        const val ACTION_SYNC_LANGUAGE = "com.acechess.viethoa.ACTION_SYNC_LANGUAGE"
        const val EXTRA_LANGUAGE = "extra_language"

        @Volatile
        private var sIsRunning = false

        fun isServiceRunning(): Boolean = sIsRunning
    }

    private var currentLang: String = AppPreferences.LANG_VI
    private val mainHandler = Handler(Looper.getMainLooper())
    private var pendingSingleTap: Runnable? = null
    private var lastTapUpTime: Long = 0L

    private var windowManager: WindowManager? = null

    // Đầu bong bóng nổi (Bubble Head)
    private var bubbleView: View? = null
    private var bubbleParams: WindowManager.LayoutParams? = null

    // Vùng thùng rác (Remove Target)
    private var removeTargetView: View? = null
    private var removeTargetContent: View? = null
    private var imgRemoveBubble: ImageView? = null
    private var removeParams: WindowManager.LayoutParams? = null
    private var isRemoveTargetAdded = false

    // Cửa sổ nổi toàn màn hình (Overlay Window)
    private var overlayWindow: View? = null
    private var windowParams: WindowManager.LayoutParams? = null
    private var isWindowVisible = false

    // Menu Dropdown nhấn đúp (Quick Navigation Menu)
    private var quickMenuBackdrop: View? = null
    private var quickMenuCard: View? = null
    private var quickMenuScroll: ScrollView? = null
    private var quickMenuHeader: TextView? = null
    private var quickMenuItemsContainer: LinearLayout? = null
    private var quickMenuParams: WindowManager.LayoutParams? = null
    private var isQuickMenuVisible = false
    private var expandedGroupId: String? = null

    private var touchSlop: Int = 0
    private var isDragging = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        sIsRunning = true
        currentLang = AppPreferences.getLanguage(this)
        windowManager = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        touchSlop = ViewConfiguration.get(this).scaledTouchSlop

        createNotificationChannel()
        startInForeground()

        initBubbleView()
        initRemoveTargetView()
        initOverlayWindow()
        initQuickMenu()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_SYNC_LANGUAGE) {
            val newLang = AppPreferences.normalizeLanguage(
                intent.getStringExtra(EXTRA_LANGUAGE) ?: AppPreferences.getLanguage(this)
            )
            if (newLang != currentLang) {
                syncLanguage(newLang)
            }
        }
        return START_STICKY
    }

    private fun syncLanguage(newLang: String) {
        currentLang = newLang
        val manager = getSystemService(NotificationManager::class.java)
        manager?.notify(NOTIF_ID, buildForegroundNotification())

        overlayWindow?.findViewById<TextView>(R.id.tv_window_title)?.text =
            if (currentLang == AppPreferences.LANG_EN) "AceChess Wiki" else "Cẩm Nang AceChess"

        overlayWindow?.findViewById<WebView>(R.id.mini_webview)?.let { wv ->
            wv.evaluateJavascript("try{localStorage.setItem('acechess-lang','$currentLang')}catch(e){}", null)
            wv.loadUrl(WebConstants.applyLanguageToUrl(wv.url, currentLang))
        }

        if (isQuickMenuVisible) {
            renderQuickMenuItems()
        }
    }

    override fun onDestroy() {
        sIsRunning = false
        mainHandler.removeCallbacksAndMessages(null)
        pendingSingleTap = null
        try {
            bubbleView?.let {
                if (it.isAttachedToWindow) windowManager?.removeView(it)
            }
        } catch (e: Exception) {
            Log.e(TAG, "Error removing bubbleView on destroy", e)
        }

        try {
            removeTargetView?.let {
                if (it.isAttachedToWindow) windowManager?.removeView(it)
            }
        } catch (e: Exception) {
            Log.e(TAG, "Error removing removeTargetView on destroy", e)
        }

        try {
            quickMenuBackdrop?.let {
                if (it.isAttachedToWindow) windowManager?.removeView(it)
            }
        } catch (e: Exception) {
            Log.e(TAG, "Error removing quickMenuBackdrop on destroy", e)
        }

        try {
            overlayWindow?.let {
                if (it.isAttachedToWindow) windowManager?.removeView(it)
            }
        } catch (e: Exception) {
            Log.e(TAG, "Error removing overlayWindow on destroy", e)
        }

        super.onDestroy()
    }

    private fun startInForeground() {
        val notification = buildForegroundNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(
                NOTIF_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
            )
        } else {
            startForeground(NOTIF_ID, notification)
        }
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                "Bong bóng trợ lý Ace Chess",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "Duy trì bong bóng tra cứu in-game"
                setShowBadge(false)
            }
            val manager = getSystemService(NotificationManager::class.java)
            manager?.createNotificationChannel(channel)
        }
    }

    private fun buildForegroundNotification(): Notification {
        val intent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP
        }
        val flags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        } else {
            PendingIntent.FLAG_UPDATE_CURRENT
        }
        val pendingIntent = PendingIntent.getActivity(this, 0, intent, flags)

        val largeIcon = try {
            BitmapFactory.decodeResource(resources, R.drawable.ic_notification_large)
        } catch (_: Exception) {
            null
        }

        val isEn = currentLang == AppPreferences.LANG_EN
        val builder = NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle(
                if (isEn) "AceChess Assistant Bubble Running" else "Bong bóng trợ lý Ace Chess đang chạy"
            )
            .setContentText(
                if (isEn) {
                    "Tap once for Wiki, double-tap for Quick Menu"
                } else {
                    "Chạm 1 lần mở cẩm nang • Nhấn đúp mở Menu nhanh"
                }
            )
            .setSmallIcon(R.drawable.ic_notification)
            .setContentIntent(pendingIntent)
            .setOngoing(true)
            .setPriority(NotificationCompat.PRIORITY_LOW)

        if (largeIcon != null) {
            builder.setLargeIcon(largeIcon)
        }
        return builder.build()
    }

    @SuppressLint("InflateParams", "ClickableViewAccessibility")
    private fun initBubbleView() {
        bubbleView = LayoutInflater.from(this).inflate(R.layout.floating_bubble_head, null)

        val dm = DisplayMetrics()
        windowManager?.defaultDisplay?.getRealMetrics(dm)
        val initialY = (dm.heightPixels * 0.35f).toInt()

        val layoutType = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        } else {
            @Suppress("DEPRECATION")
            WindowManager.LayoutParams.TYPE_PHONE
        }

        bubbleParams = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            layoutType,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = dm.widthPixels - (65 * dm.density).toInt()
            y = initialY
        }

        bubbleView?.setOnTouchListener(object : View.OnTouchListener {
            private var touchInitialX = 0
            private var touchInitialY = 0
            private var touchStartX = 0f
            private var touchStartY = 0f
            private var touchStartTime: Long = 0L

            override fun onTouch(v: View?, event: MotionEvent?): Boolean {
                val params = bubbleParams ?: return false
                val wm = windowManager ?: return false

                when (event?.action) {
                    MotionEvent.ACTION_DOWN -> {
                        touchInitialX = params.x
                        touchInitialY = params.y
                        touchStartX = event.rawX
                        touchStartY = event.rawY
                        touchStartTime = System.currentTimeMillis()
                        isDragging = false
                        return true
                    }

                    MotionEvent.ACTION_MOVE -> {
                        val diffX = event.rawX - touchStartX
                        val diffY = event.rawY - touchStartY

                        if (!isDragging && (abs(diffX) > touchSlop || abs(diffY) > touchSlop)) {
                            isDragging = true
                            hideQuickMenu()
                            pendingSingleTap?.let { mainHandler.removeCallbacks(it) }
                            pendingSingleTap = null
                            showRemoveTarget()
                        }

                        if (isDragging) {
                            params.x = (touchInitialX + diffX).toInt()
                            params.y = (touchInitialY + diffY).toInt()
                            bubbleView?.let { wm.updateViewLayout(it, params) }

                            val overRemove = isInsideRemoveTarget(event.rawX, event.rawY)
                            updateRemoveTargetState(overRemove)
                        }
                        return true
                    }

                    MotionEvent.ACTION_UP -> {
                        val duration = System.currentTimeMillis() - touchStartTime
                        val totalDiff = hypot(event.rawX - touchStartX, event.rawY - touchStartY)
                        val droppedInTrash = isDragging && isInsideRemoveTarget(event.rawX, event.rawY)

                        hideRemoveTarget()

                        if (droppedInTrash) {
                            pendingSingleTap?.let { mainHandler.removeCallbacks(it) }
                            pendingSingleTap = null
                            hideQuickMenu()
                            performHaptic()
                            val msg = if (currentLang == AppPreferences.LANG_EN) {
                                "Floating bubble turned off"
                            } else {
                                "Đã tắt bong bóng trợ lý"
                            }
                            Toast.makeText(this@FloatingBubbleService, msg, Toast.LENGTH_SHORT).show()
                            stopSelf()
                            return true
                        }

                        if (!isDragging || (duration < 250 && totalDiff < touchSlop)) {
                            val now = System.currentTimeMillis()
                            pendingSingleTap?.let { mainHandler.removeCallbacks(it) }
                            pendingSingleTap = null

                            if (isQuickMenuVisible) {
                                lastTapUpTime = 0L
                                hideQuickMenu()
                            } else if (now - lastTapUpTime <= DOUBLE_TAP_TIMEOUT_MS) {
                                lastTapUpTime = 0L
                                performHaptic()
                                showQuickMenu()
                            } else {
                                lastTapUpTime = now
                                val runnable = Runnable {
                                    pendingSingleTap = null
                                    if (!isQuickMenuVisible) {
                                        toggleOverlayWindow()
                                    }
                                }
                                pendingSingleTap = runnable
                                mainHandler.postDelayed(runnable, DOUBLE_TAP_TIMEOUT_MS)
                            }
                        } else {
                            animateBubbleToEdge()
                        }
                        return true
                    }
                }
                return false
            }
        })

        try {
            windowManager?.addView(bubbleView, bubbleParams)
        } catch (e: Exception) {
            Log.e(TAG, "Cannot add bubble view to window manager", e)
        }
    }

    @SuppressLint("InflateParams")
    private fun initRemoveTargetView() {
        removeTargetView = LayoutInflater.from(this).inflate(R.layout.floating_remove_target, null)
        removeTargetContent = removeTargetView?.findViewById(R.id.flRemoveBubbleContent)
        imgRemoveBubble = removeTargetView?.findViewById(R.id.imgRemoveBubble)

        val layoutType = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        } else {
            @Suppress("DEPRECATION")
            WindowManager.LayoutParams.TYPE_PHONE
        }

        removeParams = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            layoutType,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL
        }
        removeTargetView?.visibility = View.GONE
    }

    private fun showRemoveTarget() {
        if (!isRemoveTargetAdded && removeTargetView != null) {
            try {
                windowManager?.addView(removeTargetView, removeParams)
                isRemoveTargetAdded = true
            } catch (e: Exception) {
                Log.e(TAG, "Cannot add remove target view", e)
            }
        } else if (isRemoveTargetAdded && removeTargetView != null && isWindowVisible) {
            try {
                windowManager?.removeView(removeTargetView)
                windowManager?.addView(removeTargetView, removeParams)
            } catch (_: Exception) {}
        }
        removeTargetView?.visibility = View.VISIBLE
    }

    private fun hideRemoveTarget() {
        if (removeTargetView?.visibility == View.VISIBLE) {
            removeTargetView?.visibility = View.GONE
            updateRemoveTargetState(false)
        }
    }

    private fun isInsideRemoveTarget(rawX: Float, rawY: Float): Boolean {
        val target = removeTargetContent ?: return false
        val view = removeTargetView ?: return false
        if (view.visibility != View.VISIBLE) return false

        val loc = IntArray(2)
        target.getLocationOnScreen(loc)
        val targetCenterX = loc[0] + target.width / 2
        val targetCenterY = loc[1] + target.height / 2
        val distance = hypot((rawX - targetCenterX).toDouble(), (rawY - targetCenterY).toDouble())
        return distance < (target.width * 1.3)
    }

    private fun updateRemoveTargetState(overTarget: Boolean) {
        imgRemoveBubble?.let { img ->
            if (overTarget) {
                img.animate().scaleX(1.3f).scaleY(1.3f).setDuration(120).start()
            } else {
                img.animate().scaleX(1.0f).scaleY(1.0f).setDuration(120).start()
            }
        }
    }

    private fun performHaptic() {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                val vibratorManager = getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager
                vibratorManager?.defaultVibrator?.vibrate(VibrationEffect.createOneShot(50, VibrationEffect.DEFAULT_AMPLITUDE))
            } else {
                @Suppress("DEPRECATION")
                val v = getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
                v?.vibrate(50)
            }
        } catch (_: Throwable) {}
    }

    private fun animateBubbleToEdge() {
        val dm = DisplayMetrics()
        windowManager?.defaultDisplay?.getRealMetrics(dm)
        val screenWidth = dm.widthPixels
        val bubbleWidth = if ((bubbleView?.width ?: 0) > 0) bubbleView!!.width else (52 * dm.density).toInt()
        val params = bubbleParams ?: return

        val targetX = if (params.x + bubbleWidth / 2 < screenWidth / 2) 10 else screenWidth - bubbleWidth - 10

        ValueAnimator.ofInt(params.x, targetX).apply {
            duration = 220
            interpolator = DecelerateInterpolator()
            addUpdateListener { anim ->
                params.x = anim.animatedValue as Int
                try {
                    bubbleView?.let {
                        if (it.isAttachedToWindow) windowManager?.updateViewLayout(it, params)
                    }
                } catch (_: Exception) {}
            }
            start()
        }
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        updateLayoutForOrientation()
        if (isQuickMenuVisible) {
            hideQuickMenu()
        }
        if (!isWindowVisible) {
            animateBubbleToEdge()
        }
    }

    private fun isLandscape(): Boolean {
        return resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE
    }

    private fun updateLayoutForOrientation() {
        val isLand = isLandscape()
        overlayWindow?.findViewById<View>(R.id.layout_window_header)?.let { header ->
            val headerHeight = if (isLand) {
                (32 * resources.displayMetrics.density).toInt()
            } else {
                (36 * resources.displayMetrics.density).toInt()
            }
            header.layoutParams?.let { lp ->
                lp.height = headerHeight
                header.layoutParams = lp
            }
        }
        overlayWindow?.requestApplyInsets()
    }

    @SuppressLint("InflateParams", "SetJavaScriptEnabled")
    private fun initOverlayWindow() {
        overlayWindow = LayoutInflater.from(this).inflate(R.layout.floating_window_overlay, null)
        updateLayoutForOrientation()

        overlayWindow?.setOnApplyWindowInsetsListener { _, insets ->
            val topInset = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                if (insets.isVisible(android.view.WindowInsets.Type.statusBars())) {
                    insets.getInsets(android.view.WindowInsets.Type.statusBars()).top
                } else {
                    0
                }
            } else {
                @Suppress("DEPRECATION")
                insets.systemWindowInsetTop
            }
            overlayWindow?.findViewById<View>(R.id.view_status_bar_spacer)?.let { spacer ->
                if (topInset > 0) {
                    if (spacer.layoutParams?.height != topInset) {
                        spacer.layoutParams?.height = topInset
                        spacer.requestLayout()
                    }
                    spacer.visibility = View.VISIBLE
                } else {
                    spacer.visibility = View.GONE
                }
            }
            insets
        }

        val layoutType = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        } else {
            @Suppress("DEPRECATION")
            WindowManager.LayoutParams.TYPE_PHONE
        }

        windowParams = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.MATCH_PARENT,
            layoutType,
            WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or 
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or 
                WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.CENTER
        }

        // Thanh trượt SeekBar chỉnh độ trong suốt từ 25% đến 100%
        val tvOpacity = overlayWindow?.findViewById<TextView>(R.id.tv_opacity_val)
        val seekBarAlpha = overlayWindow?.findViewById<SeekBar>(R.id.seekBarOverlayAlpha)
        seekBarAlpha?.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(seekBar: SeekBar?, progress: Int, fromUser: Boolean) {
                val p = max(progress, 25)
                val alpha = p / 100f
                overlayWindow?.alpha = alpha
                tvOpacity?.text = "$p%"
            }

            override fun onStartTrackingTouch(seekBar: SeekBar?) {}
            override fun onStopTrackingTouch(seekBar: SeekBar?) {}
        })

        // Mini WebView
        val progressBar = overlayWindow?.findViewById<ProgressBar>(R.id.mini_web_progress)
        val miniWeb = overlayWindow?.findViewById<WebView>(R.id.mini_webview)

        val isEmulator = Build.FINGERPRINT.startsWith("generic") ||
                Build.FINGERPRINT.startsWith("unknown") ||
                Build.MODEL.contains("google_sdk") ||
                Build.MODEL.contains("Emulator") ||
                Build.MODEL.contains("Android SDK built for x86") ||
                Build.HARDWARE.contains("goldfish") ||
                Build.HARDWARE.contains("ranchu")

        miniWeb?.apply {
            // Tối ưu hiệu năng: Trên thiết bị thật dùng Hardware Layer (GPU) để lướt siêu mượt, không giật lag
            if (isEmulator) {
                setLayerType(View.LAYER_TYPE_SOFTWARE, null)
            } else {
                setLayerType(View.LAYER_TYPE_HARDWARE, null)
            }
            scrollBarStyle = View.SCROLLBARS_INSIDE_OVERLAY
            isVerticalScrollBarEnabled = true
            isHorizontalScrollBarEnabled = false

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
                setSupportZoom(false)
                builtInZoomControls = false
                displayZoomControls = false
                cacheMode = WebSettings.LOAD_DEFAULT
                mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
                userAgentString = "$userAgentString ${WebConstants.USER_AGENT_SUFFIX}"
            }

            // NGUYÊN TẮC 5: Cửa sổ mini của bong bóng TUYỆT ĐỐI KHÔNG gắn cầu nối JS
            // (Không addJavascriptInterface ở đây)

            webChromeClient = object : WebChromeClient() {
                override fun onProgressChanged(view: WebView?, newProgress: Int) {
                    progressBar?.apply {
                        if (newProgress < 100) {
                            visibility = View.VISIBLE
                            progress = newProgress
                        } else {
                            visibility = View.GONE
                        }
                    }
                }
            }

            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                    val urlString = request?.url?.toString() ?: return false
                    // Kiểm tra allowlist: chỉ cho tải trong danh sách
                    if (WebConstants.isAllowedUrl(urlString)) {
                        return false
                    }
                    // URL ngoài allowlist -> Mở bằng trình duyệt ngoài
                    try {
                        val intent = Intent(Intent.ACTION_VIEW, request.url).apply {
                            flags = Intent.FLAG_ACTIVITY_NEW_TASK
                        }
                        context.startActivity(intent)
                    } catch (e: Exception) {
                        Log.e(TAG, "Cannot open external browser for $urlString", e)
                    }
                    return true
                }

                override fun onRenderProcessGone(view: WebView?, detail: RenderProcessGoneDetail?): Boolean {
                    Log.w(TAG, "Mini WebView render process gone!")
                    view?.apply {
                        setLayerType(View.LAYER_TYPE_SOFTWARE, null)
                        post { loadUrl(WebConstants.DEFAULT_WEB_URL) }
                    }
                    return true
                }
            }

            loadUrl(WebConstants.buildWikiUrl("/", currentLang))
        }
    }

    @SuppressLint("InflateParams")
    private fun initQuickMenu() {
        val backdrop = LayoutInflater.from(this).inflate(R.layout.floating_bubble_menu, null)
        quickMenuBackdrop = backdrop
        quickMenuCard = backdrop.findViewById(R.id.quick_menu_card)
        quickMenuScroll = backdrop.findViewById(R.id.quick_menu_scroll)
        quickMenuHeader = backdrop.findViewById(R.id.tv_quick_menu_header)
        quickMenuItemsContainer = backdrop.findViewById(R.id.quick_menu_items_container)

        backdrop.setOnClickListener {
            hideQuickMenu()
        }
        quickMenuCard?.setOnClickListener {
            // Consume clicks inside menu card so backdrop does not dismiss unintentionally
        }

        val layoutType = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        } else {
            @Suppress("DEPRECATION")
            WindowManager.LayoutParams.TYPE_PHONE
        }

        quickMenuParams = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.MATCH_PARENT,
            layoutType,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
        }
    }

    private fun showQuickMenu() {
        val backdrop = quickMenuBackdrop ?: return
        val params = quickMenuParams ?: return
        currentLang = AppPreferences.getLanguage(this)
        renderQuickMenuItems()
        positionQuickMenuCard()

        if (!isQuickMenuVisible) {
            try {
                windowManager?.addView(backdrop, params)
                isQuickMenuVisible = true
                bringBubbleToFront()
            } catch (e: Exception) {
                Log.e(TAG, "Cannot show quick dropdown menu", e)
            }
        }
    }

    private fun hideQuickMenu() {
        val backdrop = quickMenuBackdrop ?: return
        if (isQuickMenuVisible) {
            try {
                if (backdrop.isAttachedToWindow) {
                    windowManager?.removeView(backdrop)
                }
            } catch (e: Exception) {
                Log.e(TAG, "Cannot hide quick dropdown menu", e)
            } finally {
                isQuickMenuVisible = false
            }
        }
    }

    private fun positionQuickMenuCard() {
        val card = quickMenuCard ?: return
        val scroll = quickMenuScroll ?: return
        val bParams = bubbleParams ?: return
        val dm = DisplayMetrics()
        windowManager?.defaultDisplay?.getRealMetrics(dm)

        val d = dm.density
        val screenW = dm.widthPixels
        val screenH = dm.heightPixels
        val bubbleW = if ((bubbleView?.width ?: 0) > 0) bubbleView!!.width else (54 * d).toInt()
        val margin = (10 * d).toInt()
        val menuW = min((252 * d).toInt(), max((180 * d).toInt(), screenW - bubbleW - margin * 3))
        val maxListH = (screenH * 0.62f).toInt()

        val cardLp = (card.layoutParams as? FrameLayout.LayoutParams)
            ?: FrameLayout.LayoutParams(menuW, FrameLayout.LayoutParams.WRAP_CONTENT)
        cardLp.width = menuW
        cardLp.gravity = Gravity.TOP or Gravity.START

        val onRightHalf = (bParams.x + bubbleW / 2) > (screenW / 2)
        val rawLeft = if (onRightHalf) bParams.x - menuW - margin else bParams.x + bubbleW + margin
        cardLp.leftMargin = rawLeft.coerceIn(margin, max(margin, screenW - menuW - margin))

        card.measure(
            View.MeasureSpec.makeMeasureSpec(menuW, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(screenH, View.MeasureSpec.AT_MOST)
        )
        val estH = min(card.measuredHeight, (screenH * 0.78f).toInt())
        val topSafe = (28 * d).toInt()
        val maxTop = max(topSafe, screenH - estH - margin)
        cardLp.topMargin = bParams.y.coerceIn(topSafe, maxTop)
        card.layoutParams = cardLp

        val scrollLp = scroll.layoutParams
        scrollLp.height = FrameLayout.LayoutParams.WRAP_CONTENT
        scroll.layoutParams = scrollLp
        card.post {
            if (scroll.height > maxListH) {
                scroll.layoutParams = scroll.layoutParams.apply { height = maxListH }
            }
        }
    }

    private fun renderQuickMenuItems() {
        val container = quickMenuItemsContainer ?: return
        val d = resources.displayMetrics.density
        val isEn = currentLang == AppPreferences.LANG_EN

        quickMenuHeader?.text = if (isEn) "Quick Navigation" else "Điều hướng nhanh"
        container.removeAllViews()

        val goldColor = ContextCompat.getColor(this, R.color.gold_primary)
        val textPrimary = ContextCompat.getColor(this, R.color.text_primary)
        val textSecondary = ContextCompat.getColor(this, R.color.text_secondary)
        val accentBg = Color.argb(38, 230, 184, 0)

        // Home item
        container.addView(buildQuickMenuRow(
            label = WebConstants.HOME_ITEM.title(currentLang),
            trailing = null,
            textColor = goldColor,
            bgColor = accentBg,
            bold = true,
            indentDp = 8,
            d = d
        ) {
            navigateOverlayToRoute(WebConstants.HOME_ITEM.path)
        })

        // 5 Dropdown groups matching Desktop & Web
        for (group in WebConstants.NAV_GROUPS) {
            val isOpen = expandedGroupId == group.id
            container.addView(buildQuickMenuRow(
                label = group.title(currentLang),
                trailing = if (isOpen) "▾" else "▸",
                textColor = if (isOpen) goldColor else textPrimary,
                bgColor = if (isOpen) Color.argb(24, 255, 255, 255) else Color.TRANSPARENT,
                bold = true,
                indentDp = 8,
                d = d
            ) {
                expandedGroupId = if (isOpen) null else group.id
                renderQuickMenuItems()
                positionQuickMenuCard()
            })

            if (isOpen) {
                for (item in group.items) {
                    container.addView(buildQuickMenuRow(
                        label = "• ${item.title(currentLang)}",
                        trailing = null,
                        textColor = textSecondary,
                        bgColor = Color.TRANSPARENT,
                        bold = false,
                        indentDp = 20,
                        d = d
                    ) {
                        navigateOverlayToRoute(item.path)
                    })
                }
            }
        }
    }

    private fun buildQuickMenuRow(
        label: String,
        trailing: String?,
        textColor: Int,
        bgColor: Int,
        bold: Boolean,
        indentDp: Int,
        d: Float,
        onClick: () -> Unit
    ): View {
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = (2 * d).toInt()
            }
            setPadding((indentDp * d).toInt(), (8 * d).toInt(), (10 * d).toInt(), (8 * d).toInt())
            background = GradientDrawable().apply {
                cornerRadius = 8 * d
                setColor(bgColor)
            }
            isClickable = true
            isFocusable = true
            setOnClickListener { onClick() }
        }

        val tvLabel = TextView(this).apply {
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            text = label
            setTextColor(textColor)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, if (bold) 13f else 12.5f)
            setTypeface(typeface, if (bold) Typeface.BOLD else Typeface.NORMAL)
            maxLines = 1
            ellipsize = TextUtils.TruncateAt.END
        }
        row.addView(tvLabel)

        if (!trailing.isNullOrEmpty()) {
            val tvArrow = TextView(this).apply {
                text = trailing
                setTextColor(textColor)
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
                setPadding((6 * d).toInt(), 0, 0, 0)
            }
            row.addView(tvArrow)
        }
        return row
    }

    private fun navigateOverlayToRoute(route: String) {
        hideQuickMenu()
        currentLang = AppPreferences.getLanguage(this)
        val url = WebConstants.buildWikiUrl(route, currentLang)
        overlayWindow?.findViewById<TextView>(R.id.tv_window_title)?.text =
            if (currentLang == AppPreferences.LANG_EN) "AceChess Wiki" else "Cẩm Nang AceChess"
        overlayWindow?.findViewById<WebView>(R.id.mini_webview)?.let { wv ->
            wv.evaluateJavascript("try{localStorage.setItem('acechess-lang','$currentLang')}catch(e){}", null)
            wv.loadUrl(url)
        }
        if (!isWindowVisible) {
            showOverlayWindow()
        }
    }

    private fun bringBubbleToFront() {
        bubbleView?.let { bv ->
            if (bv.isAttachedToWindow) {
                try {
                    windowManager?.removeView(bv)
                    windowManager?.addView(bv, bubbleParams)
                } catch (e: Exception) {
                    Log.e(TAG, "Error bringing bubble to front", e)
                }
            }
        }
    }

    private fun toggleOverlayWindow() {
        if (isWindowVisible) {
            hideOverlayWindow()
        } else {
            showOverlayWindow()
        }
    }

    private fun showOverlayWindow() {
        if (!isWindowVisible && overlayWindow != null) {
            try {
                overlayWindow?.findViewById<TextView>(R.id.tv_window_title)?.text =
                    if (currentLang == AppPreferences.LANG_EN) "AceChess Wiki" else "Cẩm Nang AceChess"
                updateLayoutForOrientation()
                windowManager?.addView(overlayWindow, windowParams)
                overlayWindow?.requestApplyInsets()
                isWindowVisible = true
                // Đảm bảo bong bóng luôn hiển thị trên cùng (Z-order topmost)
                // để người dùng bấm lại vào bong bóng là thu nhỏ/đóng cẩm nang
                bringBubbleToFront()
            } catch (e: Exception) {
                Log.e(TAG, "Cannot show overlay window", e)
            }
        }
    }

    private fun hideOverlayWindow() {
        if (isWindowVisible && overlayWindow != null) {
            try {
                if (overlayWindow?.isAttachedToWindow == true) {
                    windowManager?.removeView(overlayWindow)
                }
                isWindowVisible = false
            } catch (e: Exception) {
                Log.e(TAG, "Cannot hide overlay window", e)
            }
        }
    }
}
