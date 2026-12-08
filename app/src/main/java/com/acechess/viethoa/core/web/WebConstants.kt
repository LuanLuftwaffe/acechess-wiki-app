package com.acechess.viethoa.core.web

import java.net.URI
import com.acechess.viethoa.BuildConfig

object WebConstants {
    const val DEFAULT_WEB_URL = "https://covuonggia.vercel.app"
    const val USER_AGENT_SUFFIX = "AceChessMobileApp/2.0"

    private val OFFICIAL_DOMAINS = listOf(
        "covuonggia.vercel.app",
        "covuonggia-wiki.vercel.app"
    )

    private val DEBUG_DOMAINS = listOf(
        "localhost",
        "127.0.0.1"
    )

    val ALLOWED_DOMAINS: List<String>
        get() = if (BuildConfig.DEBUG) {
            OFFICIAL_DOMAINS + DEBUG_DOMAINS
        } else {
            OFFICIAL_DOMAINS
        }

    fun isAllowedHost(host: String?): Boolean {
        if (host.isNullOrBlank()) return false
        val normalizedHost = host.lowercase().trim()
        return ALLOWED_DOMAINS.any { allowed ->
            normalizedHost == allowed || normalizedHost.endsWith(".$allowed")
        }
    }

    fun isAllowedUrl(urlString: String?): Boolean {
        if (urlString.isNullOrBlank()) return false
        return try {
            val uri = URI(urlString.trim())
            val scheme = uri.scheme?.lowercase()
            if (scheme != "http" && scheme != "https") return false
            isAllowedHost(uri.host)
        } catch (_: Exception) {
            false
        }
    }

    data class NavItem(
        val path: String,
        val vi: String,
        val en: String
    ) {
        fun title(lang: String): String = if (lang == "en") en else vi
    }

    data class NavGroup(
        val id: String,
        val vi: String,
        val en: String,
        val items: List<NavItem>
    ) {
        fun title(lang: String): String = if (lang == "en") en else vi
    }

    val HOME_ITEM = NavItem(path = "/", vi = "Trang Chủ", en = "Home")

    val NAV_GROUPS: List<NavGroup> = listOf(
        NavGroup(
            id = "guides",
            vi = "Nhập Môn",
            en = "Guides",
            items = listOf(
                NavItem("/guide?tab=basic", "Lối Chơi & Quy Tắc", "Gameplay & Rules"),
                NavItem("/guide?tab=onboarding", "Cẩm Nang Nhập Môn", "Beginner Guide"),
                NavItem("/mechanics", "Từ Điển Cơ Chế", "Mechanics Glossary"),
                NavItem("/starter-lineups", "Đội Hình Làm Quen", "Starter Lineups"),
                NavItem("/giftcode", "Giftcode", "Gift Codes"),
                NavItem("/minigame", "Minigame Tân Thủ", "Beginner Minigame")
            )
        ),
        NavGroup(
            id = "lineups",
            vi = "Đội Hình & Meta",
            en = "Lineups & Meta",
            items = listOf(
                NavItem("/lineups", "Sao Chép Mã Đội Hình", "Copy Lineup Codes"),
                NavItem("/tier-list?tab=explore", "BXH Chung", "Overall Tier List"),
                NavItem("/tier-list?tab=equipments", "BXH Trang Bị", "Equipment Tier List"),
                NavItem("/tier-list?tab=commanders", "Tier List Kỳ Thủ", "Chessplayer Tier List"),
                NavItem("/tier-list?tab=heros", "BXH Tướng", "Hero Tier List"),
                NavItem("/tier-list?tab=talents", "BXH Thiên Phú", "Talent Tier List"),
                NavItem("/tier-list?tab=combo", "Combo Tướng + Trang bị", "Hero + Equip Combos")
            )
        ),
        NavGroup(
            id = "gallery",
            vi = "Bách Khoa Toàn Thư",
            en = "Gallery",
            items = listOf(
                NavItem("/explore/hero-catalog", "Tướng", "Heroes"),
                NavItem("/explore/equipment-catalog", "Trang Bị", "Equipment"),
                NavItem("/explore/talent-catalog", "Thiên Phú", "Talents"),
                NavItem("/explore/effect-catalog", "Thẻ Hiệu Ứng", "Effect Cards"),
                NavItem("/players", "Hồ Sơ Kỳ Thủ", "Chessplayers"),
                NavItem("/achievements", "Bảng Thành Tựu", "Achievements")
            )
        ),
        NavGroup(
            id = "tools",
            vi = "Công Cụ",
            en = "Tools",
            items = listOf(
                NavItem("/team-builder", "Xây đội hình", "Team Builder"),
                NavItem("/guide-builder", "Tạo Cẩm Nang", "Guide Builder"),
                NavItem("/tier-builder", "Tạo Bảng Xếp Hạng", "Tier Maker"),
                NavItem("/dream-deck", "Bộ Bài Trang Chu", "Dream Deck"),
                NavItem("/analysis/equipment-value", "Định Giá Trang Bị", "Equipment Value"),
                NavItem("/analysis/dps", "Thử Sát Thương (DPS)", "DPS Calculator"),
                NavItem("/analysis/draw", "Mô Phỏng Rút Thẻ", "Draw Simulator")
            )
        ),
        NavGroup(
            id = "modes",
            vi = "Chế Độ",
            en = "Modes",
            items = listOf(
                NavItem("/modes/diamond-frenzy", "Cuồng Triều Kim Cương", "Diamond Frenzy"),
                NavItem("/modes/diamond-frenzy?tab=ranking-packs", "BXH Gói Khởi Đầu", "Starter Pack Ranking")
            )
        )
    )

    fun buildWikiUrl(route: String, lang: String): String {
        val cleanLang = if (lang == "en") "en" else "vi"
        val normalizedRoute = when {
            route.isBlank() -> "/"
            route.startsWith("/") -> route
            else -> "/$route"
        }
        val sep = if (normalizedRoute.contains("?")) "&" else "?"
        return "$DEFAULT_WEB_URL$normalizedRoute${sep}lang=$cleanLang"
    }

    fun applyLanguageToUrl(currentUrl: String?, lang: String): String {
        val cleanLang = if (lang == "en") "en" else "vi"
        if (currentUrl.isNullOrBlank() || !isAllowedUrl(currentUrl)) {
            return buildWikiUrl("/", cleanLang)
        }
        return try {
            val uri = URI(currentUrl.trim())
            val path = if (uri.path.isNullOrBlank()) "/" else uri.path
            val existingParams = (uri.query ?: "")
                .split("&")
                .filter { it.isNotBlank() && !it.startsWith("lang=") }
            val queryParts = existingParams + "lang=$cleanLang"
            "$DEFAULT_WEB_URL$path?${queryParts.joinToString("&")}"
        } catch (_: Exception) {
            buildWikiUrl("/", cleanLang)
        }
    }
}
