<template>
	<div class="top">
		<slot name="left"><h1>{{ title }}</h1></slot>
		<div class="grow"></div>
		<slot />
		<select v-if="showClient" class="select clientpick" :value="store.client" @change="setClient($event.target.value)">
			<option value="">All clients</option>
			<option v-for="c in store.boot.clients" :key="c.name" :value="c.name">{{ c.client_name }}</option>
		</select>
	</div>
</template>
<script setup>
import { store, setClient } from "../store";
defineProps({ title: String, showClient: { type: Boolean, default: true } });
</script>
