import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import path from 'path';
import {defineConfig, loadEnv} from 'vite';
import flowbiteReact from "flowbite-react/plugin/vite";

export default defineConfig(({mode}) => {
    const env = loadEnv(mode, '.', '');
    return {
        plugins: [react(), tailwindcss(), flowbiteReact()],
        define: {},
        publicDir: path.resolve(__dirname, './src/public'),
        resolve: {
            alias: {
                '@': path.resolve(__dirname, './src'),
            },
        },
        server: {
            // HMR is disabled in AI Studio via DISABLE_HMR env var.
            // Do not modifyâfile watching is disabled to prevent flickering during agent edits.
            hmr: process.env.DISABLE_HMR !== 'true',
            // Disable file watching when DISABLE_HMR is true to save CPU during agent edits.
            watch: process.env.DISABLE_HMR === 'true' ? null : {},
            // The Python FastAPI backend (../backend) runs standalone on its own port; proxy API
            // calls to it during `vite dev` so relative /api/... fetches in src/ keep working.
            proxy: {
                '/api': {
                    target: env.BACKEND_URL || 'http://localhost:8000',
                    changeOrigin: true,
                },
            },
        },
    };
});
