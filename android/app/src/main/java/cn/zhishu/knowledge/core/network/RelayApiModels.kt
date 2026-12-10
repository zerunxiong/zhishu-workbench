package cn.zhishu.knowledge.core.network

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
internal data class RelayErrorDto(
    val error: String = "",
    val message: String = "",
)

@Serializable
internal data class HealthResponseDto(
    val ok: Boolean = false,
    val service: String = "",
    val ts: String = "",
    val message: String = "",
)

@Serializable
internal data class PushJsonRequestDto(
    val text: String,
    val url: String,
    @SerialName("source_app") val sourceApp: String,
    val kind: String,
)

@Serializable
internal data class PushResponseDto(
    val ok: Boolean = false,
    val id: String = "",
    val kind: String = "",
    @SerialName("image_r2_key") val imageR2Key: String? = null,
    @SerialName("created_at") val createdAt: String = "",
)

@Serializable
internal data class FeedResponseDto(
    val ok: Boolean = false,
    val items: List<FeedCardDto> = emptyList(),
    val results: List<FeedCardDto> = emptyList(),
)

@Serializable
internal data class FeedCardDto(
    @SerialName("record_id") val recordId: String = "",
    val id: String = "",
    val platform: String = "",
    @SerialName("source_sub") val sourceSub: String = "",
    val category: String = "",
    val subcategory: String = "",
    val title: String = "",
    @SerialName("one_liner") val oneLiner: String = "",
    val summary: String = "",
    @SerialName("density_score") val densityScore: Double? = null,
    @SerialName("thumb_r2_key") val thumbR2Key: String = "",
    @SerialName("source_url") val sourceUrl: String = "",
    val url: String = "",
    @SerialName("updated_at") val updatedAt: String = "",
    @SerialName("created_at") val createdAt: String = "",
    @SerialName("thumb_url") val thumbUrl: String? = null,
)

@Serializable
internal data class ScheduleResponseDto(
    val ok: Boolean = false,
    val items: List<ScheduleItemDto> = emptyList(),
    val results: List<ScheduleItemDto> = emptyList(),
)

@Serializable
internal data class ScheduleItemDto(
    val id: String = "",
    val title: String = "",
    val kind: String = "event",
    @SerialName("start_at") val startAt: String = "",
    @SerialName("end_at") val endAt: String = "",
    @SerialName("due_at") val dueAt: String = "",
    val location: String = "",
    @SerialName("source_label") val sourceLabel: String = "",
    @SerialName("source_group") val sourceGroup: String = "",
    @SerialName("evidence_quote") val evidenceQuote: String = "",
    val notes: String = "",
    val status: String = "open",
    @SerialName("updated_at") val updatedAt: String = "",
    @SerialName("created_at") val createdAt: String = "",
)

@Serializable
internal data class E2eeCapturePayloadDto(
    @SerialName("capture_id") val captureId: String,
    val kind: String,
    val text: String,
    val url: String,
    @SerialName("source_app") val sourceApp: String,
    @SerialName("image_base64") val imageBase64: String? = null,
    @SerialName("image_mime") val imageMime: String? = null,
)
