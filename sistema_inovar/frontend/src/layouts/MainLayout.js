// src/layouts/MainLayout.js
import React from 'react';
import { Outlet } from 'react-router-dom';
import Navbar from '../components/navbar';
import { PageAccessProvider } from '../context/PageAccessContext';

const MainLayout = () => {
  return (
    <PageAccessProvider>
      <div className="min-h-screen bg-gray-100 text-gray-900 dark:bg-gray-950 dark:text-gray-100">
        <a
          href="#conteudo"
          className="sr-only z-[60] rounded-md bg-brass-500 px-3 py-2 text-sm font-semibold text-gray-950 focus:not-sr-only focus:fixed focus:left-3 focus:top-3"
        >
          Ir para o conteúdo
        </a>
        <Navbar />
        {/* O <Outlet/> renderiza a página da rota atual. */}
        <main
          id="conteudo"
          className="min-h-screen w-full bg-gray-100 p-4 pt-20 dark:bg-gray-950 sm:p-6 sm:pt-24 lg:ml-64 lg:w-[calc(100%-16rem)] lg:pt-6"
        >
          <Outlet />
        </main>
      </div>
    </PageAccessProvider>
  );
};

export default MainLayout;
