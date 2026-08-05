import streamlit as st
import subprocess
import os

st.set_page_config(
    page_title="Professional Pair Trading Scanner",
    layout="wide"
)

st.title("📈 Professional Pair Trading Scanner")
st.success("✅ Website is Running Successfully!")

st.write("Click the button below to run the scanner.")

if st.button("🚀 Run Scanner"):

    if not os.path.exists("scanner.py"):
        st.error("❌ scanner.py not found!")
        st.stop()

    with st.spinner("Running Scanner... Please wait..."):

        result = subprocess.run(
            ["python", "scanner.py"],
            capture_output=True,
            text=True
        )

        st.subheader("Console Output")
        st.code(result.stdout + "\n" + result.stderr)

        if result.returncode == 0:
            st.success("✅ Scanner Completed Successfully!")
        else:
            st.error("❌ Scanner Failed")

if os.path.exists("output"):

    st.subheader("📂 Output Files")

    for file in os.listdir("output"):
        path = os.path.join("output", file)

        with open(path, "rb") as f:
            st.download_button(
                label=f"⬇️ Download {file}",
                data=f,
                file_name=file
            )