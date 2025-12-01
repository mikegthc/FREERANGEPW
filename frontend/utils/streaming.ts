export type StreamingEvents = {
  onDelta?: (chunk: string) => void
  onResponseID?: (text: string) => void
  onSegmentDone?: () => void
  onFinal?: (result: object) => void
  onValidationReport?: (report: object) => void
  onNoOp?: (result: object) => void
  onDone?: () => void
  onError?: (err: Error) => void
}

export async function streamSSE(
  url: string,
  options: RequestInit,
  events: StreamingEvents = {}
): Promise<string> {
  const response = await fetch(url, options)
  if (!response.body) throw new Error('No response body')

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')

  let buffer = ''
  let finalResult = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const eventsList = buffer.split('\n\n')
      buffer = eventsList.pop() || ''

      for (const evt of eventsList) {
        const [rawEvent, rawData] = evt.split('\n')
        if (!rawEvent || !rawData) continue

        const eventName = rawEvent.replace('event: ', '').trim()
        const data = rawData.replace('data: ', '')

        switch (eventName) {
          case 'replacement_delta':
            finalResult += data
            events.onDelta?.(data)
            break

          case 'response_id':
            events.onResponseID?.(data)
            break

          case 'validation_report':
            events.onValidationReport?.(JSON.parse(data))
            break

          case 'segment_done':
            events.onSegmentDone?.()
            break

          case 'no_op':
            events.onNoOp?.(JSON.parse(data))
            break

          case 'replacement':
            const json = JSON.parse(data)
            events.onFinal?.(json)
            break

          case 'stream_done':
            events.onDone?.()
            break
        }
      }
    }

    return finalResult
  } catch (err: any) {
    events.onError?.(err)
    throw err
  }
}
