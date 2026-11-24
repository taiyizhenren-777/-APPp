// Official /radar/series API client module following vue3-request.mdc
// All comments are strictly ASCII.
import request from '@/utils/request'

export function getDbsWindProfile(file) {
  return request({ url: '/radar/series/dbs/wind-profile', method: 'get', params: { file } })
}

export function getDbsVerticalWind(file) {
  return request({ url: '/radar/series/dbs/vertical-wind', method: 'get', params: { file } })
}

export function getDbsSnr(file) {
  return request({ url: '/radar/series/dbs/snr', method: 'get', params: { file } })
}

export function getDbsTemperatureHumidity(file) {
  return request({ url: '/radar/series/dbs/temperature-humidity', method: 'get', params: { file } })
}

export function getDbsHeightObtainRate(file) {
  return request({ url: '/radar/series/dbs/height-obtain-rate', method: 'get', params: { file } })
}

export function getPpiScan(file, product = 'wind') {
  return request({ url: '/radar/series/ppi/scan', method: 'get', params: { file, product } })
}
