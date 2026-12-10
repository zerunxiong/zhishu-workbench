package cn.zhishu.knowledge.core.model

data class ScheduleItem(
    val id: String,
    val kind: String,
    val title: String,
    val startAt: String = "",
    val endAt: String = "",
    val dueAt: String = "",
    val location: String = "",
    val notes: String = "",
    val sourceGroup: String = "",
) {
    val isPrepTask: Boolean
        get() = kind == "prep_task"
}
