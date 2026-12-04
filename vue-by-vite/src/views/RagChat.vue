<!-- 课堂 vue-fast-pro 的提问、回答、手动上传组件，接入复盘台的日期和会话。 -->
<script setup>
import { ref, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import { api, context, notify } from '../host'

const { day, faq, previous } = context.value
const record = ref(previous)
const question = ref(previous?.question || faq[0])
const answer = ref(previous?.answer || '')
const sourceList = ref(previous?.source_list || [])
const preset = ref(faq.includes(question.value) ? question.value : null)
const loading = ref(false)
const uploadLoading = ref(false)
const fileList = ref([])
const selectedFile = ref(null)
const published = ref(day)
const usePages = ref(false)
const firstPage = ref(1)
const lastPage = ref(1)
const live = ref(false)
const error = ref('')
const uploadNotice = ref('')
const modes = { live: '现场调用', replay: '已保存的 API 回放', no_documents: '该日没有已披露文档' }
let active = true
onBeforeUnmount(() => { active = false })

function showRecord(value) {
  record.value = value
  answer.value = value?.answer || ''
  sourceList.value = value?.source_list || []
  notify('report', { day, record: value })
}

function chooseQuestion(value) {
  question.value = value
  error.value = ''
  showRecord(null)
}

// 选择文件和移除文件时沿用课堂的手动上传流程。
const onFileChange = (file, files) => {
  selectedFile.value = file.raw
  fileList.value = files
  uploadNotice.value = ''
}
const onFileRemove = () => {
  selectedFile.value = null
  fileList.value = []
}

const doUpload = async () => {
  if (!selectedFile.value) {
    ElMessage.warning('请先选择文件')
    return
  }
  if (!published.value || (usePages.value && (!firstPage.value || lastPage.value < firstPage.value))) {
    ElMessage.warning('请检查披露日期和起止页')
    return
  }
  uploadLoading.value = true
  error.value = ''
  uploadNotice.value = ''
  const formData = new FormData()
  formData.append('file', selectedFile.value)
  formData.append('published', published.value)
  if (usePages.value) {
    formData.append('first_page', String(firstPage.value))
    formData.append('last_page', String(lastPage.value))
  }
  try {
    const res = await api.post('/upload', formData)
    if (!active) return
    uploadNotice.value = '入库成功，共切分 ' + res.data.chunk_count + ' 个文本块。'
    onFileRemove()
    showRecord(null)
  } catch (err) {
    error.value = err.response?.data?.detail || '上传请求失败，请检查后端服务是否启动'
  } finally {
    uploadLoading.value = false
  }
}

const sendQuestion = async () => {
  const submitted = question.value.trim()
  if (!submitted) {
    ElMessage.warning('请先输入问题')
    return
  }
  loading.value = true
  error.value = ''
  try {
    const res = await api.post('/ask', { question: submitted, as_of: day, live: live.value })
    if (active) showRecord({ ...res.data, question: submitted })
  } catch (err) {
    error.value = err.response?.data?.detail || '问答请求异常，请检查后端服务'
  } finally {
    loading.value = false
  }
}

async function downloadOriginal(hit) {
  try {
    const res = await api.get('/documents/' + encodeURIComponent(hit.doc_id) + '/original', { responseType: 'blob' })
    const link = document.createElement('a')
    link.href = URL.createObjectURL(res.data)
    link.download = hit.filename
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  } catch {
    error.value = '读取原件失败，请检查会话。'
  }
}
</script>

<template>
  <div class="rag-container">
    <el-card>
      <el-radio-group v-model="preset" aria-label="示例问题" :disabled="loading" @change="chooseQuestion">
        <el-radio-button v-for="(example, i) in faq" :key="example" :value="example">
          {{ i === 0 ? '核对 2024 年已披露数值' : '询问 2026 年实际值' }}
        </el-radio-button>
      </el-radio-group>
      <label for="annual-question">向年报提问</label>
      <el-input id="annual-question" v-model="question" type="textarea" :rows="3"
                :maxlength="1600" placeholder="请输入您的问题..." />
      <el-checkbox v-model="live" :disabled="!context.can_run_model">重新现场调用</el-checkbox>
      <small v-if="!context.may_research">观察员可回放已保存的回答。新问题和现场调用由研究员或管理员执行。</small>
      <div class="btn-row">
        <el-button type="primary" @click="sendQuestion" :loading="loading" :disabled="uploadLoading">查询年报</el-button>
      </div>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <div v-if="answer" class="answer-block">
        <el-alert title="回答" type="success" :closable="false" />
        <p>{{ record.question }}</p>
        <div class="answer-text">{{ answer }}</div>
        <small>{{ modes[record.mode] }}　{{ record.recorded_at }}</small>
        <div v-for="(hit, i) in sourceList" :key="i">
          <p>{{ hit.chunk_text }}</p>
          <a v-if="/^https?:\/\//i.test(hit.source_url)" :href="hit.source_url + '#page=' + hit.page"
             target="_blank" rel="noopener noreferrer">{{ hit.filename }} · 第 {{ hit.page }} 页</a>
          <el-button v-else @click="downloadOriginal(hit)">{{ hit.filename }} · 第 {{ hit.page }} 页 · 下载原件</el-button>
        </div>
      </div>
      <template v-if="context.may_research">
        <el-divider />
        <details>
          <summary>上传研究材料</summary>
          <div class="upload-fields">
            <label>材料披露日期 <input type="date" v-model="published" /></label>
            <el-checkbox v-model="usePages">仅索引指定 PDF 页</el-checkbox>
            <template v-if="usePages">
              <label>起始页 <el-input-number v-model="firstPage" :min="1" :step="1" :precision="0" /></label>
              <label>截止页 <el-input-number v-model="lastPage" :min="firstPage || 1" :step="1" :precision="0" /></label>
            </template>
          </div>
          <el-upload class="upload-area" action="" :auto-upload="false" accept=".pdf,.txt" :limit="1"
                     :file-list="fileList" @change="onFileChange" @remove="onFileRemove">
            <template #trigger><el-button>选择文件</el-button></template>
            <el-button type="primary" :loading="uploadLoading" :disabled="!context.configured || loading" @click="doUpload">
              确认上传入库
            </el-button>
            <template #tip><small>支持 PDF、UTF-8 TXT，每份上限 16 MB。上传时调用向量 API。</small></template>
          </el-upload>
          <el-alert v-if="uploadNotice" :title="uploadNotice" type="success" :closable="false" />
        </details>
      </template>
    </el-card>
  </div>
</template>
