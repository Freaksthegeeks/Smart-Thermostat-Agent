import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import datetime
import json
from pathlib import Path
import random
from collections import defaultdict

class SmartThermostatAgent:
    KNOWLEDGE_FILE = Path("knowledge.json")
    def __init__(self):
        if 'knowledge_base' not in st.session_state:
            st.session_state.knowledge_base = {}
        if 'observations' not in st.session_state:
            st.session_state.observations = []
        if 'energy_cost' not in st.session_state:
            st.session_state.energy_cost = 0.0
        if 'current_temp' not in st.session_state:
            st.session_state.current_temp = 22.0
        if 'rule_list' not in st.session_state:
            # rule_list holds structured rules loaded from JSON; checked before learned KB
            st.session_state.rule_list = []
        # Load persisted knowledge (if any)
        try:
            self.load_knowledge()
        except Exception:
            # On any error, keep in-memory knowledge
            pass
        
    def observe(self, hour, occupancy, outside_temp):
        obs = {
            'hour': hour,
            'occupancy': occupancy,
            'outside_temp': outside_temp,
            'current_temp': st.session_state.current_temp,
            'timestamp': datetime.now()
        }
        st.session_state.observations.append(obs)
        return obs
    
    def learn_rules(self):
        patterns = defaultdict(list)
        new_rules = []
        for obs in st.session_state.observations:
            patterns[(obs['hour'], obs['occupancy'])].append(obs['current_temp'])
        for key, temps in patterns.items():
            if len(temps) >= 2 and key not in st.session_state.knowledge_base:
                avg = sum(temps) / len(temps)
                st.session_state.knowledge_base[key] = avg
                h, occ = key
                occ_str = "Occupied" if occ else "Empty"
                # record as a human-friendly line for UI
                new_rules.append(f"Hour {h:02d}, {occ_str} → {avg:.1f}°C")
                # also add a structured learned rule to rule_list so it's evaluated first next time
                learned_rule = {"hour": int(h), "occupancy": bool(occ), "target": float(avg), "source": "learned"}
                # avoid duplicates in rule_list
                exists = False
                for r in st.session_state.rule_list:
                    try:
                        if r.get('hour') == learned_rule['hour'] and r.get('occupancy') == learned_rule['occupancy']:
                            exists = True
                            break
                    except Exception:
                        continue
                if not exists:
                    st.session_state.rule_list.append(learned_rule)
        # persist updated knowledge
        if new_rules:
            try:
                self.save_knowledge()
            except Exception:
                # Non-fatal: continue if save fails
                pass
        return new_rules

    def _encode_key(self, hour, occupancy):
        """Encode (hour, occupancy) tuple into a string key for JSON."""
        return f"{int(hour)}|{1 if occupancy else 0}"

    def _decode_key(self, key):
        """Decode string key back to (hour, occupancy)."""
        h_str, occ_str = key.split("|")
        return int(h_str), bool(int(occ_str))

    def rule_matches(self, rule, hour, occupancy, outside_temp):
        """Return True if the structured rule matches the current observation."""
        # Hours: support 'hour' exact, 'hours' list, or 'hour_range' [start,end]
        if 'hour' in rule:
            if int(rule['hour']) != int(hour):
                return False
        elif 'hours' in rule:
            if int(hour) not in [int(h) for h in rule['hours']]:
                return False
        elif 'hour_range' in rule:
            start, end = rule['hour_range']
            if not (int(start) <= int(hour) <= int(end)):
                return False

        # Occupancy: if provided (True/False), it must match; if omitted or null, accept both
        if 'occupancy' in rule and rule['occupancy'] is not None:
            if bool(rule['occupancy']) != bool(occupancy):
                return False

        # Outside temp conditions: allow {'gt': x} and/or {'lt': y}
        if 'outside_temp' in rule and rule['outside_temp'] is not None:
            ot = rule['outside_temp']
            if 'gt' in ot and not (outside_temp > float(ot['gt'])):
                return False
            if 'lt' in ot and not (outside_temp < float(ot['lt'])):
                return False

        return True

    def load_knowledge(self):
        """Load knowledge rules from KNOWLEDGE_FILE into session_state.rule_list and knowledge_base.
        Supports two formats:
        - legacy dict of encoded keys: {"7|1": 23.0, ...}
        - structured: {"rules": [ {"hour":7, "occupancy":1, "target":23}, ... ] }
        """
        if not self.KNOWLEDGE_FILE.exists():
            return
        raw = json.loads(self.KNOWLEDGE_FILE.read_text())
        # Legacy format (dict of encoded keys -> temp)
        if isinstance(raw, dict) and not raw.get('rules'):
            for k, v in raw.items():
                try:
                    h, occ = self._decode_key(k)
                    st.session_state.knowledge_base[(h, occ)] = v
                except Exception:
                    continue
            return

        # Structured format
        rules = raw.get('rules') if isinstance(raw, dict) else None
        if not rules and isinstance(raw, list):
            rules = raw
        if not rules:
            return

        for r in rules:
            # store raw structured rule for evaluation
            st.session_state.rule_list.append(r)
            # if rule is simple (hour + occupancy + target), also populate knowledge_base
            try:
                if 'hour' in r and 'occupancy' in r and 'target' in r:
                    h = int(r['hour'])
                    occ = bool(r['occupancy'])
                    st.session_state.knowledge_base[(h, occ)] = float(r['target'])
                elif 'hour_range' in r and 'occupancy' in r and 'target' in r:
                    start, end = r['hour_range']
                    for h in range(int(start), int(end) + 1):
                        st.session_state.knowledge_base[(h, bool(r['occupancy']))] = float(r['target'])
                elif 'hours' in r and 'occupancy' in r and 'target' in r:
                    for h in r['hours']:
                        st.session_state.knowledge_base[(int(h), bool(r['occupancy']))] = float(r['target'])
            except Exception:
                # ignore malformed entries for population purposes
                continue

    def save_knowledge(self):
        """Save st.session_state.knowledge_base to KNOWLEDGE_FILE as JSON."""
        data = {}
        for (h, occ), temp in st.session_state.knowledge_base.items():
            key = self._encode_key(h, occ)
            data[key] = temp
        self.KNOWLEDGE_FILE.write_text(json.dumps(data, indent=2))
    
    def apply_knowledge(self, hour, occupancy, outside_temp):
        # First check structured rules loaded from knowledge.json (user-defined and learned)
        for rule in st.session_state.get('rule_list', []):
            try:
                if self.rule_matches(rule, hour, occupancy, outside_temp):
                    target = float(rule.get('target'))
                    rule_text = f"Rule matched: {rule.get('source', 'json')} -> target={target}"
                    return target, rule_text
            except Exception:
                # skip malformed rule
                continue

        # Next check the simple learned knowledge base keyed by (hour, occupancy)
        key = (hour, occupancy)
        if key in st.session_state.knowledge_base:
            target = st.session_state.knowledge_base[key]
            rule_text = f"Learned rule for hour={hour}, occupancy={occupancy}"
        else:
            # Defaults
            if occupancy:
                target = 23 if 7 <= hour <= 9 or 17 <= hour <= 22 else 21
            else:
                target = 19
            rule_text = f"Default rule for occupancy={occupancy}"
        if outside_temp > 30:
            target -= 1
            rule_text += " + hot adj"
        elif outside_temp < 5:
            target += 1
            rule_text += " + cold adj"
        return target, rule_text
    
    def calculate_energy_cost(self, old, new):
        cost = abs(new - old) * 0.5
        st.session_state.energy_cost += cost
        return cost

def main():
    st.set_page_config(page_title="Smart Thermostat", layout="wide")
    st.title("🌡️ Smart Thermostat Agent")
    agent = SmartThermostatAgent()

    col1, col2 = st.columns([2, 1])
    with col1:
        st.subheader("Current Temperature")
        st.metric("Indoor", f"{st.session_state.current_temp:.1f}°C")

        # Use a unique form key to avoid duplicates
        with st.form("input_form_main"):
            st.markdown("### New Observation")
            now_hr = datetime.now().hour
            c1, c2, c3 = st.columns(3)
            with c1:
                hour = st.selectbox("Hour", list(range(24)), index=now_hr)
            with c2:
                occupancy = st.selectbox(
                    "Occupancy",
                    [False, True],
                    index=0,
                    format_func=lambda x: "Occupied" if x else "Empty"
                )
            with c3:
                outside = st.slider("Outside Temp (°C)", -10.0, 45.0, 25.0)
            submit = st.form_submit_button("Update")

        if submit:
            agent.observe(hour, occupancy, outside)
            new_temp, rule_used = agent.apply_knowledge(hour, occupancy, outside)
            old_temp = st.session_state.current_temp
            cost = agent.calculate_energy_cost(old_temp, new_temp)
            st.session_state.current_temp = new_temp
            new_rules = agent.learn_rules()
            st.success(f"Set {old_temp:.1f}°C → {new_temp:.1f}°C (Cost {cost:.1f})")
            st.info(rule_used)
            if new_rules:
                st.markdown("#### New Rules Learned")
                for r in new_rules:
                    st.write(f"- {r}")

    with col2:
        st.subheader("Stats")
        st.metric("Total Energy Cost", f"{st.session_state.energy_cost:.1f}")
        st.metric("Observations", len(st.session_state.observations))
        st.metric("Rules Learned", len(st.session_state.knowledge_base))

    if st.session_state.knowledge_base:
        st.subheader("Knowledge Base")
        df_kb = pd.DataFrame([
            {"Hour": f"{h:02d}:00", "Occupancy": "Occupied" if o else "Empty", "Temp": f"{t:.1f}°C"}
            for (h, o), t in st.session_state.knowledge_base.items()
        ])
        st.dataframe(df_kb, use_container_width=True)

    if st.session_state.observations:
        st.subheader("Recent Observations")
        recent = st.session_state.observations[-10:]
        df_obs = pd.DataFrame([
            {
                "Time": o['timestamp'].strftime("%H:%M:%S"),
                "Hour": f"{o['hour']:02d}:00",
                "Occupancy": "Occupied" if o['occupancy'] else "Empty",
                "Outside": f"{o['outside_temp']:.1f}°C",
                "SetTemp": f"{o['current_temp']:.1f}°C"
            }
            for o in recent
        ])
        st.dataframe(df_obs, use_container_width=True)

    if len(st.session_state.observations) > 1:
            st.subheader("Temperature History")
            times = [o['timestamp'] for o in st.session_state.observations]
            indoor = [o['current_temp'] for o in st.session_state.observations]
            outdoor = [o['outside_temp'] for o in st.session_state.observations]

            fig = go.Figure()
            fig.add_trace(go.Scatter(x=times, y=indoor, mode='lines+markers', name='Indoor', line_color='red'))
            fig.add_trace(go.Scatter(x=times, y=outdoor, mode='lines+markers', name='Outside', line_color='blue'))
            fig.update_layout(xaxis_title="Time", yaxis_title="°C", hovermode='x unified')
            st.plotly_chart(fig, use_container_width=True)

    st.sidebar.header("Quick Actions")
    if st.sidebar.button("Generate Random Day"):
        for hr in range(24):
            occ = True if (7 <= hr <= 9 or 17 <= hr <= 22) else random.choice([True, False])
            out = 15 + 15 * random.random()
            agent.observe(hr, occ, out)
            tgt, _ = agent.apply_knowledge(hr, occ, out)
            agent.calculate_energy_cost(st.session_state.current_temp, tgt)
            st.session_state.current_temp = tgt
        agent.learn_rules()
        st.sidebar.success("Random day generated")

    if st.sidebar.button("Reset All"):
        for k in ['knowledge_base', 'observations', 'energy_cost', 'current_temp']:
            st.session_state.pop(k, None)
        st.sidebar.success("Reset complete")

if __name__ == "__main__":
    main()
