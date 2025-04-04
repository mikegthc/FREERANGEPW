<template>
    <footer class="w-full text-center text-[0.55rem] font-light text-gray-400 hover:text-gray-500 pr-4 pb-4 cursor-default print:hidden">
        <span :title="backendVersion.build">Backend: {{ backendVersion.version }}</span> | 
        <span :title="frontendVersion.build">Frontend: {{ frontendVersion.version }}</span> 
    </footer>
</template>
  
<script lang="ts" setup>
    import { useVersion } from '~/composables/useVersion'

    const frontendVersion = useVersion('frontend')
    const backendVersion = useVersion('backend')
</script>