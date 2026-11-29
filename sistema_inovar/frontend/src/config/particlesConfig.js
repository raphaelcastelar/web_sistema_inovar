// src/config/particlesConfig.js
import BRAND from '../brand';
const particlesConfig = {
    fpsLimit: 120,
    interactivity: {
        events: {
            onHover: {
                enable: true,
                mode: "repulse",
            },
            resize: true,
        },
        modes: {
            repulse: {
                distance: 60,
                duration: 0.4,
            },
        },
    },
    particles: {
        color: {
            value: BRAND.particulas?.ponto || "#a5b4fc", // Cor índigo claro, combina com o tema
        },
        links: {
            color: BRAND.particulas?.linha || "#4f46e5", // Cor índigo mais escura
            distance: 150,
            enable: true,
            opacity: 0.3,
            width: 1,
        },
        move: {
            direction: "none",
            enable: true,
            outModes: {
                default: "bounce",
            },
            random: false,
            speed: 1,
            straight: false,
        },
        number: {
            density: {
                enable: true,
                area: 800,
            },
            value: 80,
        },
        opacity: {
            value: 0.3,
        },
        shape: {
            type: "circle",
        },
        size: {
            value: { min: 1, max: 5 },
        },
    },
    detectRetina: true,
};

export default particlesConfig;