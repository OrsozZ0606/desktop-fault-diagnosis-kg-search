import axios from 'axios'

const apiBase = (import.meta.env.VITE_API_BASE || '/api') + '/search-lab'
const http = axios.create({
  baseURL: apiBase,
  timeout: 120000,
})

export const searchLabArtifactUrl = name => `${apiBase}/artifacts/${encodeURIComponent(name)}`

export async function searchLabRequest(path, body) {
  try {
    return (body ? await http.post(path, body) : await http.get(path)).data
  } catch (error) {
    const detail = error.response?.data?.detail
    if (detail === 'DEEPSEEK_NOT_CONFIGURED') throw new Error('尚未配置 DeepSeek 密钥，请先运行本地密钥配置命令。')
    if (error.code === 'ECONNABORTED') throw new Error('搜索请求超时，可减少模型调用次数后重试。')
    throw new Error(typeof detail === 'string' ? detail : error.response ? '请求参数不合法或服务暂不可用。' : '无法连接搜索服务，请检查后端。')
  }
}
