<template>
    <footer class="w-full text-center text-[0.55rem] font-light text-gray-400 hover:text-gray-500 pr-4 pb-4 cursor-default print:hidden">
        <span :title="backendVersion.build">Version {{ backendVersion.version }}</span>
    </footer>
</template>
  
<script lang="ts" setup>
    import { useVersion } from '~/composables/useVersion'

    const backendVersion = useVersion()
</script>