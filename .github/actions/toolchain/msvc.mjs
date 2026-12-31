// Persist only the SDK/compiler variables needed by later Actions steps.
import { execFileSync } from 'node:child_process'
import { appendFileSync } from 'node:fs'
import { dirname } from 'node:path'

const env = process.env
const keys = [
  'INCLUDE', 'LIB', 'LIBPATH', 'VCINSTALLDIR', 'WindowsSdkDir',
  'WindowsSDKVersion', 'VCToolsInstallDir', 'VSCMD_ARG_TGT_ARCH',
]
const settings = keys.map(key => {
  if (!env[key] || /[\r\n]/.test(env[key])) throw Error('Invalid ' + key)
  return key + '=' + env[key]
})
const folders = ['cl.exe', 'rc.exe'].map(exe => {
  const matches = execFileSync('where.exe', [exe], { encoding: 'utf8' })
  return dirname(matches.split(/\r?\n/)[0])
})
appendFileSync(env.GITHUB_ENV, ['MOON_CC=cl.exe', ...settings, ''].join('\n'))
appendFileSync(env.GITHUB_PATH, [...folders, ''].join('\n'))
