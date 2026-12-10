package cn.zhishu.knowledge.core.network

import cn.zhishu.knowledge.core.model.FeedCard
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.core.model.ScheduleItem

class CommercialCloudTransport : RelayTransport {
    override val mode: RelayMode = RelayMode.COMMERCIAL_CLOUD

    override suspend fun health(): RelayHealth {
        throw UnsupportedOperationException(UNSUPPORTED_MESSAGE)
    }

    override suspend fun push(request: PushCapture): PushReceipt {
        throw UnsupportedOperationException(UNSUPPORTED_MESSAGE)
    }

    override suspend fun feed(): List<FeedCard> {
        throw UnsupportedOperationException(UNSUPPORTED_MESSAGE)
    }

    override suspend fun schedule(): List<ScheduleItem> {
        throw UnsupportedOperationException(UNSUPPORTED_MESSAGE)
    }

    companion object {
        const val UNSUPPORTED_MESSAGE = "该传输模式服务端尚未开放"
    }
}
