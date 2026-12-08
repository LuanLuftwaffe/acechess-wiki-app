package com.acechess.viethoa.core.preferences

import android.content.Context

/**
 * Stores persistent user preferences shared between MainActivity/HandbookScreen
 * and FloatingBubbleService.
 */
object AppPreferences {
    private const val PREFS_NAME = "acechess_prefs"
    private const val KEY_LANGUAGE = "language"
    private const val KEY_SHOW_BUBBLE_GUIDE = "show_bubble_guide"

    const val LANG_VI = "vi"
    const val LANG_EN = "en"

    fun normalizeLanguage(lang: String?): String {
        return if (lang?.lowercase() == LANG_EN) LANG_EN else LANG_VI
    }

    fun getLanguage(context: Context): String {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        return normalizeLanguage(prefs.getString(KEY_LANGUAGE, LANG_VI))
    }

    fun setLanguage(context: Context, lang: String): String {
        val normalized = normalizeLanguage(lang)
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_LANGUAGE, normalized)
            .apply()
        return normalized
    }

    fun shouldShowBubbleGuide(context: Context): Boolean {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        return prefs.getBoolean(KEY_SHOW_BUBBLE_GUIDE, true)
    }

    fun setShowBubbleGuide(context: Context, show: Boolean) {
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_SHOW_BUBBLE_GUIDE, show)
            .apply()
    }
}
