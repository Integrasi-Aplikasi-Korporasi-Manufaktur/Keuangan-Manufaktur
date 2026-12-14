<script setup lang="ts">
import { ref } from "vue";

import { requestToken, ProblemError } from "../../api";
import { dashboard, setSession } from "../../store";
import type { Problem } from "../../types";

const CLIENTS = ["fin-demo", "fin-checker", "fin-manager", "crm-kel7", "scm-kel8", "hrm-kel12"];
const clientId = ref("fin-demo");
const secret = ref("demo");
const loading = ref(false);
const problem = ref<Problem | null>(dashboard.problem);

async function login() {
  loading.value = true;
  problem.value = null;
  try {
    const token = await requestToken(clientId.value, secret.value);
    setSession(token, clientId.value);
  } catch (error) {
    problem.value =
      error instanceof ProblemError
        ? error.problem
        : { code: "NETWORK_ERROR", message: "API tidak dapat dijangkau", request_id: "-" };
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <main class="login-page">
    <div class="login-shell">
      <div class="login-card">
        <section class="login-form" aria-label="Masuk dashboard">
          <div class="brand">
            <svg class="mark" viewBox="0 0 40 40" aria-hidden="true">
              <circle cx="20" cy="20" r="11" fill="none" stroke="currentColor" stroke-width="2.6" />
              <circle cx="20" cy="20" r="3" fill="currentColor" />
              <g stroke="currentColor" stroke-width="2.4" stroke-linecap="round">
                <path d="M20 3v6M20 31v6M3 20h6M31 20h6M8 8l4.2 4.2M27.8 27.8L32 32M32 8l-4.2 4.2M12.2 27.8L8 32" />
              </g>
            </svg>
            <div class="brandtext">
              <b>Panata Jaya</b>
              <span>Divisi Keuangan</span>
            </div>
          </div>

          <p class="org">PT Panata Jaya Mandiri</p>
          <h1>Keuangan</h1>
          <h2>Masuk</h2>
          <p class="lead">Token demo per divisi. Secret bawaan <code>demo</code>.</p>

          <p v-if="problem" class="alert" role="alert">
            <strong>{{ problem.code }}</strong> {{ problem.message }}
            <span class="rid">request_id: {{ problem.request_id }}</span>
          </p>

          <form class="auth-form" @submit.prevent="login">
            <label>
              Klien
              <select v-model="clientId">
                <option v-for="client in CLIENTS" :key="client" :value="client">{{ client }}</option>
              </select>
            </label>
            <label>
              Secret
              <input v-model="secret" type="password" autocomplete="current-password" required />
            </label>
            <button class="btn" type="submit" :disabled="loading">
              {{ loading ? "Memeriksa…" : "Masuk" }}
            </button>
          </form>
        </section>

        <figure class="login-visual">
          <img
            src="../../assets/img/parts.webp"
            alt="Komponen throttle body pada mesin kendaraan"
            width="1280"
            height="853"
          />
          <figcaption>
            Ilustrasi suku cadang otomotif. Foto: Shixart1985, CC BY 2.0, Wikimedia Commons.
          </figcaption>
        </figure>
      </div>
    </div>

    <footer class="login-credits">
      <p>
        Foto suku cadang oleh
        <a
          href="https://commons.wikimedia.org/wiki/File:Car_engine_part_shows_details_of_throttle_body_and_surrounding_components_during_a_repair_in_a_garage.jpg"
          target="_blank"
          rel="noreferrer"
          >Shixart1985</a
        >, CC BY 2.0, Wikimedia Commons. Ilustrasi, bukan aset PT Panata Jaya Mandiri. Ikon gear digambar
        untuk proyek ini.
      </p>
    </footer>
  </main>
</template>
