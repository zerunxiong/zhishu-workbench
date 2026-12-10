package cn.zhishu.knowledge.core.model

data class FeedCard(
    val id: String,
    val title: String,
    val summary: String,
    val category: String,
    val subcategory: String = "",
    val sourceApp: String = "",
    val sourceBreadcrumb: String = "",
    val url: String = "",
    val thumbUrl: String? = null,
    val score: Double? = null,
    val updatedAt: String = "",
) {
    val isEntertainment: Boolean
        get() = category == CategoryCatalog.ENTERTAINMENT_CATEGORY
}
