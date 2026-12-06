import { useState } from 'react'
export function CopyButton({ text, children, className = '' }: { text: string; children: React.ReactNode; className?: string }) {
  const [copied, setCopied] = useState(false)
  const [manual, setManual] = useState(false)
  async function copy() {
    try { await navigator.clipboard.writeText(text); setCopied(true); setTimeout(() => setCopied(false), 2500) }
    catch { setManual(true) }
  }
  return <><button type="button" className={className} onClick={() => void copy()}>{copied ? '✓ 已复制' : children}</button><span className="sr-only" aria-live="polite">{copied ? '复制成功' : ''}</span>{manual && <div className="manual-copy"><label>浏览器未允许剪贴板访问，请选择并复制<textarea readOnly value={text} onFocus={e => e.target.select()} /></label><button onClick={() => setManual(false)}>关闭</button></div>}</>
}
