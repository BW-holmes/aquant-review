import { shallowRef } from 'vue'
import axios from 'axios'

export const context = shallowRef(null)
export const api = axios.create({ timeout: 90000 })

// Streamlit 从自己的站点提供组件资源，只有同源的父窗口可以设置会话。
function post(type, fields) {
  window.parent.postMessage({ isStreamlitMessage: true, type, ...fields }, window.location.origin)
}

export function notify(event, data = {}) {
  post('streamlit:setComponentValue', { dataType: 'json', value: { event, id: crypto.randomUUID(), ...data } })
}

export function connect() {
  window.addEventListener('message', (event) => {
    if (event.source !== window.parent || event.origin !== window.location.origin) return
    if (event.data?.type !== 'streamlit:render') return
    const args = event.data.args
    api.defaults.baseURL = args.api_url
    if (args.access_token) api.defaults.headers.common.Authorization = 'Bearer ' + args.access_token
    else delete api.defaults.headers.common.Authorization
    document.documentElement.classList.toggle('dark', event.data.theme?.base !== 'light')
    document.documentElement.style.backgroundColor = event.data.theme?.backgroundColor || 'transparent'
    context.value = args
  })
  api.interceptors.response.use(undefined, (error) => {
    if (error.response?.status === 401 && error.config?.headers?.Authorization) notify('expired')
    return Promise.reject(error)
  })
  const root = document.getElementById('app')
  new ResizeObserver(() => post('streamlit:setFrameHeight', { height: Math.ceil(root.getBoundingClientRect().height) })).observe(root)
  post('streamlit:componentReady', { apiVersion: 1 })
}
