<!-- Login.vue 项目的登录页 -->
<script setup>
import { ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, notify } from '../host'

const registered = useRoute().query.registered || ''
const busy = ref(false)
const error = ref('')
const loginForm = ref({
  username: registered,
  password: ''
})

// 处理登录请求的函数，点击登录按钮时执行
const handleLogin = async () => {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const res = await api.post(
      '/auth/login',
      loginForm.value
    )
    loginForm.value.password = ''
    notify('login', { token: res.data.access_token })
  } catch (e) {
    error.value = e.response?.data?.detail || '登录失败，请检查后端服务。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="login-container">
    <el-card class="login-card" shadow="hover">
      <h2>登录复盘台</h2>
      <el-alert v-if="registered" title="注册成功，请登录。" type="success" :closable="false" />
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <el-form :model="loginForm" label-width="70px" @submit.prevent="handleLogin">
        <el-form-item label="用户名" prop="username">
          <el-input v-model="loginForm.username" placeholder="请输入用户名" aria-label="用户名" autocomplete="username" :maxlength="32" />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input v-model="loginForm.password" placeholder="请输入密码" aria-label="密码" type="password" autocomplete="current-password" :maxlength="128" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" native-type="submit" :loading="busy" style="width: 100%;">
            登录
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>
  </div>
</template>
