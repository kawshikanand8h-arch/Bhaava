import streamlit as st

from bhaava.core.exceptions import PlanError
from bhaava.services.cache import AudioCache
from bhaava.services.projects import Projects
from bhaava.ui.session_state import Studio, draft_for


def switch(fresh, notice):
    st.session_state.studio = fresh
    st.session_state.project_notice = notice
    st.session_state.project_reset = True
    st.rerun()


def manage(state, cases):
    with st.expander(f"Projects · {state.project_name or 'Unsaved session'}", key="projects"):
        if state.provider != "Offline tones":
            st.caption("Local project storage is available for the offline provider only.")
            return
        store = Projects(state.root)
        try:
            records, bad = store.catalog()
            if bad:
                st.warning(f"Skipped {bad} invalid or incompatible project manifests.")
            st.caption("New and Open replace this session. Save first. Only locally generated recordings can be saved.")
            if len(state.histories) > 1:
                scene = st.selectbox("Rendered dialogues", list(state.histories),
                                     format_func=lambda key: f"{key[0]} · {key[2]} · {key[1]}")
                if st.button("Load rendered dialogue", disabled=scene == state.active_key):
                    state.activate(scene)
                    switch(state, "Restored rendered dialogue.")
            st.session_state.setdefault("project_name", state.project_name)
            name = st.text_input("Project name", max_chars=80, key="project_name",
                                 help="New project starts a blank local workspace. Rename and Duplicate use the selected saved project.")
            new, save = st.columns(2)
            if new.button("New project", disabled=not name.strip()):
                fresh = Studio(draft_for(cases["EN01"]), root=state.root, cache=AudioCache(state.root))
                store.save(fresh, name)
                switch(fresh, "Created local project.")
            if save.button("Save project", disabled=not name.strip() or not state.cache.root or bool(state.recovery_warning)):
                store.save(state, name)
                switch(state, "Project saved.")
            if records:
                doc = st.selectbox("Local projects", records, format_func=lambda p: p.name, key="local_projects")
                load, rename, copy = st.columns(3)
                if load.button("Open project"):
                    switch(store.open(doc.project_id), "Project opened.")
                if rename.button("Rename project"):
                    current = state.project_id == doc.project_id
                    renamed = store.rename(doc.project_id, name, expected=state.project_modified if current else None)
                    if current:
                        state.project_name = name.strip()
                        state.project_modified = renamed.modified.isoformat()
                    switch(state, "Project renamed.")
                if copy.button("Duplicate project"):
                    duplicate = store.rename(doc.project_id, name, duplicate=True)
                    switch(store.open(duplicate.project_id), "Duplicate opened.")
        except PlanError as exc:
            st.error(str(exc))
        except (ValueError, OSError):
            st.error("Check project name, manifest version and private storage permissions.")
