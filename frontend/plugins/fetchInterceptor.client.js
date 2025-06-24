import { toast, useToast } from "~/components/ui/toast";

export default defineNuxtPlugin(() => {
    // Override $fetch globally
    const { toast } = useToast()

    const originalFetch = globalThis.$fetch;



    globalThis.$fetch = async (request, options = {}) => {
        try {
            return await originalFetch(request, options);
        } catch (error) {
            if (error?.response?.status === 401 && request != '/api/login') {
                navigateTo('/login');
                toast({
                    description: `Your session is expired.`,
                    variant: 'destructive'
                })
            }
            throw error; // Re-throw the error for other handlers
        }
    };
});
