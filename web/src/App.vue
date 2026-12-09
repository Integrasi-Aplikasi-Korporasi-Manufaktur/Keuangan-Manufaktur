<script setup lang="ts">
import AppShell from "./components/AppShell.vue";
import LoginPage from "./features/login/LoginPage.vue";
import { session } from "./store";
</script>

<template>
  <LoginPage v-if="!session.token" />
  <AppShell v-else />
</template>
