"""GovernAI - Intelligent AI Governance & Observability Platform. Lancer : python -m streamlit run app.py"""
import streamlit as st

from ui import context, registry, shell, theme

st.set_page_config(page_title="GovernAI", page_icon="ui/assets/icon.svg", layout="wide")
st.logo("ui/assets/logo.svg", icon_image="ui/assets/icon.svg", size="large")
theme.apply()


def _page(key):
    title, _, icon, view = registry.PAGES[key]

    def render():
        audit = context.audit()
        if audit is None and key not in registry.NEEDS_NO_AUDIT:
            view_empty(title)
        else:
            view(audit)

    return st.Page(render, title=title, icon=f":material/{icon}:", url_path=key, default=key == "dashboard")


def view_empty(title):
    from ui import components as C
    C.hero(title, "Aucun audit enregistré pour le moment.")
    st.button("Launch Governance Audit", type="primary", icon=":material/rocket_launch:", key="empty_launch",
              on_click=shell.launch_default)
    st.caption("Pour choisir le scénario ou importer vos décisions, utilisez le menu de la barre supérieure.")


PAGES = {key: _page(key) for key in registry.PAGES}
sections = {}
for key, (_, section, _, _) in registry.PAGES.items():
    sections.setdefault(section, []).append(PAGES[key])
current = st.navigation(sections, expanded=True)

top = st.container()
if shell.run_pending():
    st.toast("Audit enregistré", icon=":material/check_circle:")
active = context.audit()
with top:
    shell.topbar(active, PAGES)
shell.sidebar(active)
current.run()
