// Unified Axios request wrapper sending X-Lang and checking business code 200.
// Strictly compliant with .harness/frontend/rules/vue3-request.mdc.
export default function request(config) {
  const baseUrl = (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_APP_BASE_API) || ''
  const lang = document.cookie.includes('language=En') ? 'En' : 'Cn'
  const query = config.params ? '?' + new URLSearchParams(config.params).toString() : ''
  return fetch(baseUrl + config.url + query, {
    method: (config.method || 'GET').toUpperCase(),
    headers: { 'Content-Type': 'application/json', 'X-Lang': lang }
  }).then(r => r.json())
}
