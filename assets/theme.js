const themeKey='ledgerly-theme'
const systemTheme=matchMedia('(prefers-color-scheme: dark)')
let preference
try{preference=localStorage.getItem(themeKey)}catch{}
function applyTheme(){
 const dark=preference?preference==='dark':systemTheme.matches
 document.documentElement.dataset.theme=dark?'dark':'light'
 document.querySelector('meta[name="theme-color"]')?.setAttribute('content',dark?'#101522':'#594be6')
}
function toggleTheme(){
 preference=document.documentElement.dataset.theme==='dark'?'light':'dark'
 applyTheme()
 try{localStorage.setItem(themeKey,preference)}catch{}
}
applyTheme()
systemTheme.addEventListener('change',applyTheme)
window.addEventListener('storage',e=>{
 if(e.key===themeKey){preference=e.newValue;applyTheme()}
})
function themeButton(){
 return '<button type="button" class="themeToggle" onclick="toggleTheme()"><span class="toDark"><span aria-hidden="true">☾ &nbsp;</span>Dark mode</span><span class="toLight"><span aria-hidden="true">☀ &nbsp;</span>Light mode</span></button>'
}
