package cn.zhishu.knowledge.ui.capture

import android.content.Context
import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import cn.zhishu.knowledge.AppContainer
import cn.zhishu.knowledge.core.db.CaptureSyncState
import cn.zhishu.knowledge.core.db.PendingCaptureEntity
import cn.zhishu.knowledge.core.model.RelayMode
import cn.zhishu.knowledge.ui.components.SafeUrlHelper
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

class CaptureViewModel(
    private val container: AppContainer,
) : ViewModel() {

    private val _uiState = MutableStateFlow(CaptureUiState())
    val uiState: StateFlow<CaptureUiState> = _uiState.asStateFlow()

    init {
        viewModelScope.launch {
            container.captures.observeAll().collectLatest { list ->
                _uiState.update { it.copy(items = list) }
            }
        }
        viewModelScope.launch {
            container.settings.settingsFlow.collectLatest { settings ->
                val ready = (settings.relayMode == RelayMode.CLOUDFLARE || settings.relayMode == RelayMode.BORROWED) &&
                    settings.relayBaseUrl.isNotBlank() &&
                    container.settings.hasToken()
                _uiState.update { it.copy(isRelayReady = ready) }
            }
        }
    }

    fun onTextChanged(value: String) {
        _uiState.update { it.copy(textInput = value) }
    }

    fun onUrlChanged(value: String) {
        _uiState.update { it.copy(urlInput = value) }
    }

    fun onImageSelected(uri: Uri?) {
        _uiState.update { it.copy(selectedImageUri = uri) }
    }

    fun onFilterSelected(filter: QueueFilter) {
        _uiState.update { it.copy(queueFilter = filter) }
    }

    fun inspectClipboardText(rawClipboard: String?, onMessage: (String) -> Unit) {
        val text = rawClipboard?.trim().orEmpty()
        if (text.isEmpty()) {
            onMessage("剪贴板目前为空，或不包含可识别文本")
            return
        }
        val extractedUrl = SafeUrlHelper.extractFirstHttpUrl(text)
        val current = _uiState.value
        val hasDraft = current.textInput.isNotBlank() || current.urlInput.isNotBlank()

        if (!hasDraft) {
            if (extractedUrl != null) {
                val remainder = text.replace(extractedUrl, "").trim()
                _uiState.update {
                    it.copy(
                        urlInput = extractedUrl,
                        textInput = remainder,
                        detectedClipboardUrl = null,
                        detectedClipboardText = null,
                    )
                }
                onMessage("已从剪贴板识别并填入链接")
            } else {
                _uiState.update {
                    it.copy(
                        textInput = text,
                        detectedClipboardUrl = null,
                        detectedClipboardText = null,
                    )
                }
                onMessage("已粘贴剪贴板文本（未检测到 http/https 链接）")
            }
        } else {
            _uiState.update {
                it.copy(
                    detectedClipboardUrl = extractedUrl,
                    detectedClipboardText = text,
                )
            }
            if (extractedUrl == null) {
                onMessage("剪贴板含纯文本，可点击「一键填入」替换或追加")
            }
        }
    }

    fun applyDetectedClipboard(onMessage: (String) -> Unit) {
        val state = _uiState.value
        val url = state.detectedClipboardUrl
        val rawText = state.detectedClipboardText.orEmpty()
        if (url != null) {
            val remainder = rawText.replace(url, "").trim()
            _uiState.update {
                it.copy(
                    urlInput = url,
                    textInput = if (it.textInput.isBlank()) remainder else it.textInput,
                    detectedClipboardUrl = null,
                    detectedClipboardText = null,
                )
            }
            onMessage("已填入剪贴板链接")
        } else if (rawText.isNotBlank()) {
            _uiState.update {
                it.copy(
                    textInput = if (it.textInput.isBlank()) rawText else "${it.textInput}\n$rawText",
                    detectedClipboardUrl = null,
                    detectedClipboardText = null,
                )
            }
            onMessage("已填入剪贴板内容")
        }
    }

    fun dismissDetectedClipboard() {
        _uiState.update {
            it.copy(
                detectedClipboardUrl = null,
                detectedClipboardText = null,
            )
        }
    }

    fun submitCapture(context: Context, onMessage: (String) -> Unit) {
        val current = _uiState.value
        if (!current.canSubmit) return

        var cleanText = current.textInput.trim()
        var cleanUrl = current.urlInput.trim()

        // If user pasted a URL inside the text box without filling urlInput, extract it cleanly
        if (cleanUrl.isEmpty() && cleanText.isNotEmpty()) {
            val autoUrl = SafeUrlHelper.extractFirstHttpUrl(cleanText)
            if (autoUrl != null) {
                cleanUrl = autoUrl
            }
        }

        if (cleanUrl.isNotEmpty() && SafeUrlHelper.sanitizeExternalWebUrl(cleanUrl) == null) {
            onMessage("链接格式需以 http:// 或 https:// 开头")
            return
        }

        val imageUri = current.selectedImageUri
        _uiState.update { it.copy(isSubmitting = true) }

        viewModelScope.launch {
            try {
                if (imageUri != null) {
                    container.captures.enqueueWithImageUri(
                        context = context.applicationContext,
                        imageUri = imageUri,
                        text = cleanText,
                        url = cleanUrl,
                        sourceApp = "android",
                    )
                } else {
                    container.captures.enqueueTextOrLink(
                        text = cleanText,
                        url = cleanUrl,
                        sourceApp = "android",
                    )
                }

                val ready = _uiState.value.isRelayReady
                _uiState.update {
                    it.copy(
                        textInput = "",
                        urlInput = "",
                        selectedImageUri = null,
                        detectedClipboardUrl = null,
                        detectedClipboardText = null,
                        isSubmitting = false,
                    )
                }
                onMessage(
                    if (ready) {
                        "已收下并加入上传队列，后台投递中"
                    } else {
                        "已暂存到本机队列，配置 Relay 后将自动或手动上传"
                    }
                )
            } catch (ce: CancellationException) {
                throw ce
            } catch (t: Throwable) {
                _uiState.update { it.copy(isSubmitting = false) }
                onMessage("入队失败：${t.message ?: "请重试"}")
            }
        }
    }

    fun retryOne(captureId: String, onMessage: (String) -> Unit) {
        viewModelScope.launch {
            runCatching { container.captures.retryOne(captureId) }
                .onSuccess { onMessage("已重新加入上传队列") }
                .onFailure { onMessage("重试失败：${it.message ?: "请检查网络"}") }
        }
    }

    fun retryAllFailed(onMessage: (String) -> Unit) {
        viewModelScope.launch {
            runCatching { container.captures.retryAllFailed() }
                .onSuccess { onMessage("已触发全部失败项重试") }
                .onFailure { onMessage("重试失败：${it.message ?: "请稍后再试"}") }
        }
    }

    fun clearSynced(onMessage: (String) -> Unit) {
        viewModelScope.launch {
            runCatching { container.captures.clearSynced() }
                .onSuccess { onMessage("已清理 Relay 已受理的本地记录") }
                .onFailure { onMessage("清理失败：${it.message ?: "请重试"}") }
        }
    }

    fun requestDelete(item: PendingCaptureEntity, onMessage: (String) -> Unit) {
        if (item.syncState == CaptureSyncState.SYNCED) {
            deleteImmediately(item.id, onMessage)
        } else {
            _uiState.update { it.copy(pendingDeleteItem = item) }
        }
    }

    fun dismissDeleteDialog() {
        _uiState.update { it.copy(pendingDeleteItem = null) }
    }

    fun confirmDelete(onMessage: (String) -> Unit) {
        val target = _uiState.value.pendingDeleteItem ?: return
        _uiState.update { it.copy(pendingDeleteItem = null) }
        deleteImmediately(target.id, onMessage)
    }

    private fun deleteImmediately(id: String, onMessage: (String) -> Unit) {
        viewModelScope.launch {
            runCatching { container.captures.deleteOne(id) }
                .onSuccess { onMessage("已删除队列记录") }
                .onFailure { onMessage("删除失败：${it.message ?: "请重试"}") }
        }
    }

    companion object {
        fun factory(container: AppContainer): ViewModelProvider.Factory = viewModelFactory {
            initializer { CaptureViewModel(container) }
        }
    }
}
