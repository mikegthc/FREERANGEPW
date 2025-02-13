export default defineNuxtRouteMiddleware(async (to, from) => {


    const authToken = useCookie('auth_token');

    if (to.path === '/login') {
        return; // Skip middleware
    }

    if (!authToken.value) {
        return navigateTo('/login');
    }

    const { $auth } = useNuxtApp();
    //const user = await $auth.getUser();


});
