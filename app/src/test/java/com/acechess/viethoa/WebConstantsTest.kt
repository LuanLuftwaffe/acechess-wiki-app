package com.acechess.viethoa

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import com.acechess.viethoa.core.web.WebConstants

class WebConstantsTest {

    @Test
    fun testAllowedHosts() {
        assertTrue(WebConstants.isAllowedHost("covuonggia.vercel.app"))
        assertTrue(WebConstants.isAllowedHost("covuonggia-wiki.vercel.app"))
        assertTrue(WebConstants.isAllowedHost("sub.covuonggia.vercel.app"))
        assertTrue(WebConstants.isAllowedHost("localhost"))
        assertTrue(WebConstants.isAllowedHost("127.0.0.1"))

        assertFalse(WebConstants.isAllowedHost("acechess-wiki.vercel.app"))
        assertFalse(WebConstants.isAllowedHost("google.com"))
        assertFalse(WebConstants.isAllowedHost("malicious-site.com"))
        assertFalse(WebConstants.isAllowedHost("covuonggia.vercel.app.attacker.com"))
        assertFalse(WebConstants.isAllowedHost(""))
        assertFalse(WebConstants.isAllowedHost(null))
    }

    @Test
    fun testAllowedUrls() {
        assertTrue(WebConstants.isAllowedUrl("https://covuonggia.vercel.app"))
        assertTrue(WebConstants.isAllowedUrl("https://covuonggia.vercel.app/heroes"))
        assertTrue(WebConstants.isAllowedUrl("https://covuonggia-wiki.vercel.app/items?search=kiem"))
        assertTrue(WebConstants.isAllowedUrl("http://localhost:3000"))

        assertFalse(WebConstants.isAllowedUrl("https://facebook.com"))
        assertFalse(WebConstants.isAllowedUrl("javascript:alert(1)"))
        assertFalse(WebConstants.isAllowedUrl("file:///android_asset/something"))
        assertFalse(WebConstants.isAllowedUrl("ftp://covuonggia.vercel.app"))
        assertFalse(WebConstants.isAllowedUrl(""))
        assertFalse(WebConstants.isAllowedUrl(null))
    }

    @Test
    fun testBuildWikiUrlAndLanguage() {
        assertEquals("https://covuonggia.vercel.app/?lang=vi", WebConstants.buildWikiUrl("/", "vi"))
        assertEquals("https://covuonggia.vercel.app/?lang=en", WebConstants.buildWikiUrl("/", "en"))
        assertEquals(
            "https://covuonggia.vercel.app/guide?tab=basic&lang=en",
            WebConstants.buildWikiUrl("/guide?tab=basic", "en")
        )
        assertEquals(
            "https://covuonggia.vercel.app/guide?tab=basic&lang=en",
            WebConstants.applyLanguageToUrl("https://covuonggia.vercel.app/guide?tab=basic&lang=vi", "en")
        )
        assertEquals(
            "https://covuonggia.vercel.app/?lang=en",
            WebConstants.applyLanguageToUrl("https://evil.example.com/phish", "en")
        )
    }

    @Test
    fun testNavGroupsCompleteness() {
        assertEquals(5, WebConstants.NAV_GROUPS.size)
        assertTrue(WebConstants.NAV_GROUPS.all { it.items.isNotEmpty() })
        assertTrue(WebConstants.NAV_GROUPS.flatMap { it.items }.all {
            it.path.startsWith("/") && it.vi.isNotBlank() && it.en.isNotBlank()
        })
    }
}
