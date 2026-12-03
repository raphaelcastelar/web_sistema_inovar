import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import axiosInstance from '../api/axiosInstance';
import { EyeIcon, EyeSlashIcon, ExclamationCircleIcon } from '@heroicons/react/24/outline';
import LogoContabilidade from '../assets/brands/jrdiamond/jr_horizontal_escuro.png';

const inputClass =
    'h-11 w-full rounded-md border border-gray-300 bg-white px-3 text-[15px] text-gray-900 shadow-sm transition-colors ' +
    'placeholder:text-gray-400 focus:border-brass-500 focus:outline-none focus:ring-2 focus:ring-brass-500/25 ' +
    'dark:border-gray-700 dark:bg-gray-900 dark:text-gray-100';

const LoginPage = () => {
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const [showPassword, setShowPassword] = useState(false);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');
    const navigate = useNavigate();

    const handleLogin = async (e) => {
        e.preventDefault();
        setLoading(true);
        setError('');

        try {
            const response = await axiosInstance.post('/api/token/', {
                username: username,
                password: password,
            });

            localStorage.setItem('authTokens', JSON.stringify(response.data));
            navigate('/');
            window.location.reload();
        } catch (err) {
            console.error('Erro no login:', err.response?.data);
            setError(
                err.response
                    ? 'Usuário ou senha incorretos. Confira os dados e tente de novo.'
                    : 'O servidor não respondeu. Verifique sua conexão e tente de novo.'
            );
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="grid min-h-screen bg-gray-100 dark:bg-gray-950 lg:grid-cols-[minmax(22rem,5fr)_7fr]">
            {/* Cúpula: a marca e a luz que desce sobre o formulário. */}
            <section className="relative flex flex-col justify-between overflow-hidden bg-slate-950 px-6 py-8 text-white sm:px-10 lg:py-12">
                <div
                    aria-hidden="true"
                    className="login-lamp pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_80%_55%_at_35%_0%,rgba(90,156,229,0.22),transparent_70%)]"
                />
                <img
                    src={LogoContabilidade}
                    alt="JR Diamond Contabilidade"
                    className="relative h-auto w-56 object-contain object-left lg:w-72"
                />
                <div className="relative mt-10 hidden max-w-sm lg:block">
                    <p className="text-2xl font-semibold leading-snug tracking-tight text-white">
                        Empresas, obrigações fiscais, honorários e tarefas do escritório em um só lugar.
                    </p>
                    <p className="mt-4 text-sm leading-relaxed text-slate-200/70">
                        Acesso restrito à equipe JR Diamond. Use o mesmo usuário de sempre.
                    </p>
                </div>
            </section>

            <section className="flex items-start justify-center px-6 py-12 sm:items-center sm:px-10">
                <form onSubmit={handleLogin} className="w-full max-w-sm">
                    <h1 className="text-2xl font-semibold tracking-tight text-gray-900 dark:text-white">
                        Entrar no Sistema JR Diamond
                    </h1>
                    <p className="mt-1.5 text-sm text-gray-500 dark:text-gray-400">
                        Informe seu usuário e senha.
                    </p>

                    <div className="mt-8 space-y-5">
                        <div>
                            <label htmlFor="username" className="mb-1.5 block text-sm font-medium text-gray-700 dark:text-gray-300">
                                Usuário
                            </label>
                            <input
                                id="username"
                                type="text"
                                autoComplete="username"
                                autoFocus
                                required
                                className={inputClass}
                                value={username}
                                onChange={(e) => setUsername(e.target.value)}
                            />
                        </div>

                        <div>
                            <label htmlFor="password" className="mb-1.5 block text-sm font-medium text-gray-700 dark:text-gray-300">
                                Senha
                            </label>
                            <div className="relative">
                                <input
                                    id="password"
                                    type={showPassword ? 'text' : 'password'}
                                    autoComplete="current-password"
                                    required
                                    className={`${inputClass} pr-11`}
                                    value={password}
                                    onChange={(e) => setPassword(e.target.value)}
                                />
                                <button
                                    type="button"
                                    onClick={() => setShowPassword(!showPassword)}
                                    className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-md text-gray-400 hover:text-gray-700 dark:hover:text-gray-200"
                                    aria-label={showPassword ? 'Ocultar senha' : 'Mostrar senha'}
                                >
                                    {showPassword ? <EyeSlashIcon className="h-5 w-5" /> : <EyeIcon className="h-5 w-5" />}
                                </button>
                            </div>
                        </div>
                    </div>

                    {error && (
                        <p role="alert" className="mt-5 flex items-start gap-2 rounded-md border border-rose-200 bg-rose-50 px-3 py-2.5 text-sm text-rose-800 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200">
                            <ExclamationCircleIcon className="mt-0.5 h-4 w-4 flex-shrink-0" />
                            {error}
                        </p>
                    )}

                    <button
                        type="submit"
                        disabled={loading}
                        className="mt-8 flex h-11 w-full items-center justify-center gap-2 rounded-md bg-slate-900 text-[15px] font-semibold text-white transition-colors hover:bg-slate-800 disabled:cursor-wait disabled:opacity-70 dark:bg-brass-400 dark:text-gray-950 dark:hover:bg-brass-300"
                    >
                        {loading && (
                            <svg className="h-4 w-4 animate-spin" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" aria-hidden="true">
                                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                            </svg>
                        )}
                        {loading ? 'Entrando…' : 'Entrar'}
                    </button>
                </form>
            </section>
        </div>
    );
};

export default LoginPage;
