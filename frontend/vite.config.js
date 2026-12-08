import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import path from "path";

export default defineConfig({
	plugins: [vue()],
	base: "/assets/contetra_kpo/kpo/",
	build: {
		outDir: path.resolve(__dirname, "../contetra_kpo/public/kpo"),
		emptyOutDir: true,
		cssCodeSplit: false,
		rollupOptions: {
			input: path.resolve(__dirname, "src/main.js"),
			output: {
				entryFileNames: "kpo.js",
				assetFileNames: "kpo.[ext]",
				inlineDynamicImports: true,
			},
		},
	},
});
