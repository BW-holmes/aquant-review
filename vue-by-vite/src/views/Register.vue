<!-- Register.vue 注册页，仿照课上 Login.vue 的写法 -->
<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { useRouter } from 'vue-router'
import { api } from '../host'

const router = useRouter()
const busy = ref(false)
const error = ref('')

// 注册表单数据：用户名、密码、确认密码
const registerForm = ref({
  username: '',
  password: '',
  confirmPassword: '',
})

// 处理注册请求，点击注册按钮时执行
const handleRegister = async () => {
  // 1. 前端非空校验
  if (!registerForm.value.username.trim()) {
    ElMessage.warning('请输入用户名')
    return
  }
  if (!registerForm.value.password) {
    ElMessage.warning('请输入密码')
    return
  }
  if (!registerForm.value.confirmPassword) {
    ElMessage.warning('请再次输入密码')
    return
  }
  // 2. 前端校验两次密码是否一致
  if (registerForm.value.password !== registerForm.value.confirmPassword) {
    ElMessage.error('两次输入的密码不一致')
    return
  }

  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    // 3. 调用后端注册接口，后端会再次检查用户名是否重复
    const res = await api.post('/auth/register', {
      username: registerForm.value.username,
      password: registerForm.value.password,
      confirm_password: registerForm.value.confirmPassword,
    })
    // 登录页显示注册结果并填回刚注册的用户名。
    await router.push({ path: '/login', query: { registered: res.data.username } })
    registerForm.value = {
      username: '',
      password: '',
      confirmPassword: '',
    }
  } catch (e) {
    // 后端返回的错误信息（如用户名已存在）
    error.value = e.response?.data?.detail || '注册失败，请稍后重试'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="register-container">
    <el-card class="register-card" shadow="hover">
      <h2>用户注册</h2>
      <p>密码至少 8 位。新账号注册后为观察员。</p>
      <el-alert v-if="error" :title="error" type="error" :closable="false" />
      <el-form :model="registerForm" label-width="80px" @submit.prevent="handleRegister">
        <el-form-item label="用户名">
          <el-input v-model="registerForm.username" placeholder="请输入用户名" aria-label="用户名" autocomplete="username" :maxlength="32" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="registerForm.password" placeholder="请输入密码" aria-label="密码" type="password" autocomplete="new-password" :maxlength="128" show-password />
        </el-form-item>
        <el-form-item label="确认密码">
          <el-input v-model="registerForm.confirmPassword" placeholder="请再次输入密码" aria-label="确认密码" type="password" autocomplete="new-password" :maxlength="128" show-password />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" style="width: 100%;" native-type="submit" :loading="busy">
            注册
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>
  </div>
</template>
