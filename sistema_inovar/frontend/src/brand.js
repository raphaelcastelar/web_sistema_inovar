/**
 * Marca exibida pelo sistema, escolhida no build por REACT_APP_BRAND.
 * Sem a variável (produção), o sistema continua com a identidade INOVAR.
 *
 *   REACT_APP_BRAND=capital npm run build
 */
import InovarLogoLogin from './assets/logo_contabilidade.png';
import InovarLogoSidebar from './assets/logo_contabilidade2.png';
import InovarLogoRelatorio from './assets/logo_contabilidade3.png';
import CapitalLogoClaro from './assets/brands/capital/capital_logo_claro.png';
import CapitalLogoEscuro from './assets/brands/capital/capital_logo_escuro.png';
import CapitalHorizontalClaro from './assets/brands/capital/capital_horizontal_claro.png';
import CapitalMonogramaClaro from './assets/brands/capital/capital_monograma_claro.png';
import CapitalMonogramaEscuro from './assets/brands/capital/capital_monograma_escuro.png';

const BRANDS = {
    inovar: {
        chave: 'inovar',
        nomeSistema: 'Sistema Inovar',
        nomeEmpresa: 'Inovar Contabilidade',
        logoLogin: InovarLogoLogin,
        logoLoginClasse: 'w-32 h-auto mb-4',
        logoSidebar: InovarLogoSidebar,
        logoSidebarClasse: 'block h-auto max-h-20 w-[10.25rem] object-contain object-left',
        iconeClaro: InovarLogoSidebar,
        iconeEscuro: InovarLogoSidebar,
        logoRelatorio: InovarLogoRelatorio,
        loginSubtitulo: 'Acesse sua conta para continuar',
        loginBotaoClasse: 'bg-indigo-600 hover:bg-indigo-500 focus:ring-indigo-500 text-white',
        loginCampoFoco: 'focus:ring-indigo-500 focus:border-indigo-500',
        favicon: null,
    },
    capital: {
        chave: 'capital',
        nomeSistema: 'Capital Consultoria',
        nomeEmpresa: 'Capital Consultoria Empresarial',
        logoLogin: CapitalLogoClaro,
        logoLoginClasse: 'w-44 h-auto mb-6',
        logoSidebar: CapitalHorizontalClaro,
        logoSidebarClasse: 'block h-auto w-[12.5rem] object-contain object-left',
        iconeClaro: CapitalMonogramaEscuro,
        iconeEscuro: CapitalMonogramaClaro,
        logoRelatorio: CapitalLogoEscuro,
        loginSubtitulo: 'Gestão contábil e empresarial',
        loginBotaoClasse: 'bg-accent hover:bg-accent/90 focus:ring-accent text-slate-950',
        loginCampoFoco: 'focus:ring-accent focus:border-accent',
        favicon: '/brands/capital/capital.ico',
        appleTouchIcon: '/brands/capital/logo192.png',
        manifest: '/brands/capital/manifest.json',
        themeColor: '#222d32',
        particulas: { ponto: '#cf9f35', linha: '#8a9aa1' },
    },
};

const BRAND = BRANDS[(process.env.REACT_APP_BRAND || 'inovar').trim().toLowerCase()] || BRANDS.inovar;

function definirLink(rel, href) {
    if (!href) return;
    let link = document.querySelector(`link[rel="${rel}"]`);
    if (!link) {
        link = document.createElement('link');
        link.rel = rel;
        document.head.appendChild(link);
    }
    link.href = href;
}

/** Aplica marca ao documento: cores (data-brand), título, ícones e manifest. */
export function aplicarMarca() {
    document.documentElement.dataset.brand = BRAND.chave;
    document.title = BRAND.nomeSistema;
    definirLink('icon', BRAND.favicon);
    definirLink('apple-touch-icon', BRAND.appleTouchIcon);
    definirLink('manifest', BRAND.manifest);
    if (BRAND.themeColor) {
        document.querySelector('meta[name="theme-color"]')?.setAttribute('content', BRAND.themeColor);
    }
}

export default BRAND;
