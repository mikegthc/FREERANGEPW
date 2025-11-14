import { defineEventHandler, readBody, setHeader } from 'h3'
import { setResponseStatus } from 'h3'

export default defineEventHandler(async (event) => {
  try {
    const body = await readBody<{ html: string; filename?: string }>(event)
    const html = body?.html || ''
    // Use the provided filename if it includes .pdf extension, otherwise append it
    const filename = body?.filename?.endsWith('.pdf')
      ? body.filename
      : (body?.filename || 'document').replace(/[^a-z0-9\-\_\s]/gi, '_') +
        '.pdf'

    if (!html || html.trim().length === 0) {
      setResponseStatus(event, 400)
      setHeader(event, 'Content-Type', 'application/json')
      return { error: 'No HTML provided' }
    }

    const puppeteerMod: any = await import('puppeteer')

    const browser = await puppeteerMod.launch({
      headless: 'new',
      args: [
        '--no-sandbox',
        '--disable-setuid-sandbox',
        '--disable-gpu',
        '--disable-dev-shm-usage',
        '--no-zygote',
        '--font-render-hinting=none'
      ],
      executablePath: '/usr/bin/chromium-browser'
    })

    const page = await browser.newPage()
    await page.setViewport({ width: 816, height: 1120, deviceScaleFactor: 1 })
    await page.setContent(html, { waitUntil: 'networkidle0' })

    const pdf = await page.pdf({
      format: 'A4',
      printBackground: true,
      margin: { top: '20mm', right: '20mm', bottom: '20mm', left: '20mm' }
    })

    await page.close()
    await browser.close()

    setHeader(event, 'Content-Type', 'application/pdf')
    setHeader(
      event,
      'Content-Disposition',
      `attachment; filename="${filename}"`
    )
    return pdf
  } catch (error) {
    console.error('[Nuxt PDF] generation error', error)
    setResponseStatus(event, 500)
    setHeader(event, 'Content-Type', 'application/json')
    return { error: 'Failed to generate PDF' }
  }
})
