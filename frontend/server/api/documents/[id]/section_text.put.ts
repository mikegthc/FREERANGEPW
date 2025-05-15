export default defineEventHandler(async (event) => {
  const config = useRuntimeConfig()
  const id = event.context.params?.id
  const body = await readBody(event)
  
  // Get auth token from cookies
  const authCookie = getCookie(event, 'auth_token')
  
  console.log(`[DEBUG] API: section_text.put.ts called with id=${id}`);

  try {
    const data = await $fetch(`${config.backendUrl}/documents/${id}/section_text`, {
      method: 'PUT',
      body,
      headers: {
        'Authorization': `Bearer ${authCookie}`,
        'Content-Type': 'application/json'
      }
    })
    
    console.log(`[DEBUG] API: section_text.put.ts success`);
    return data;
  } catch (error: any) {
    console.error(`[DEBUG] API: Error updating section text:`, error);
    
    // Return a structured error response
    return {
      message: 'Failed to update section text',
      success: false,
      error: error.message || 'Unknown error'
    };
  }
})
