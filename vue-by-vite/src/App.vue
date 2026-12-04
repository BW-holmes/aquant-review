<script setup>
import { watch } from 'vue'
import { useRouter } from 'vue-router'
import { context } from './host'

const router = useRouter()
watch(() => context.value?.screen, (screen) => {
  if (screen) router.replace(screen === 'annual' ? '/rag' : '/login')
}, { immediate: true })
</script>

<template>
  <main v-if="context">
    <nav v-if="context.screen === 'auth'" aria-label="账号操作">
      <router-link to="/login">登录</router-link>
      <router-link to="/register">注册</router-link>
    </nav>
    <router-view :key="context.day || $route.path" />
  </main>
</template>
