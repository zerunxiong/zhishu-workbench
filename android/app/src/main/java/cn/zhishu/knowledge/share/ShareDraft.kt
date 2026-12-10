package cn.zhishu.knowledge.share

import android.net.Uri

data class ShareDraft(
    val text: String,
    val url: String,
    val sourceApp: String,
    val imageUris: List<Uri>,
) {
    val isEmpty: Boolean
        get() = text.isBlank() && url.isBlank() && imageUris.isEmpty()
}

data class ParsedTextShare(
    val text: String,
    val url: String,
    val sourceApp: String,
)
