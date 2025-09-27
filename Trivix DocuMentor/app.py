import os
import uuid
import google.generativeai as genai
from flask import Flask, render_template, request, jsonify, Response
from dotenv import load_dotenv
import pypdf
import docx

# --- Initialization ---
load_dotenv()
YOUR_KEY = "AIzaSyC-0z_MaeWLOrYvFSUgZRc4U6CM51eTSJs" # ⬅️ PASTE YOUR GOOGLE API KEY HERE
if not YOUR_KEY:
    raise ValueError("API Key not found. Please add your key to the YOUR_KEY variable.")

genai.configure(api_key=YOUR_KEY)

app = Flask(__name__, template_folder='templates')

# Create a static folder for audio files if it doesn't exist
if not os.path.exists('static'):
    os.makedirs('static')

# --- Helper Functions ---
def extract_text_from_file(file):
    """Extracts text from an uploaded file (.pdf, .docx, .txt)."""
    filename = file.filename
    if filename.endswith('.pdf'):
        try:
            pdf_reader = pypdf.PdfReader(file.stream)
            text = ""
            for page in pdf_reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
            return text
        except Exception as e:
            print(f"Error reading PDF: {e}")
            return None
    elif filename.endswith('.docx'):
        try:
            doc = docx.Document(file.stream)
            text = "\n".join([para.text for para in doc.paragraphs if para.text])
            return text
        except Exception as e:
            print(f"Error reading DOCX: {e}")
            return None
    elif filename.endswith('.txt'):
        try:
            return file.read().decode('utf-8')
        except Exception as e:
            print(f"Error reading TXT: {e}")
            return None
    else:
        return None

# --- Generator for Streaming ---
def generate_summary_and_audio(text):
    """
    A generator function that streams the summary and then sends an audio file path.
    """
    full_summary = ""
    try:
        # 1. Generate and stream the summary text
        # CORRECTED: Used the correct model name 'gemini-1.5-flash'
        model = genai.GenerativeModel('gemini-2.5-flash')
        stream = model.generate_content(
            f"Please provide a concise but comprehensive summary of the following text:\n\n{text}",
            stream=True
        )
        for chunk in stream:
            if chunk.text:
                full_summary += chunk.text
                yield chunk.text

        # 2. Generate TTS from the full summary
        # NOTE: As of now, the Gemini TTS API is not fully available in the Python SDK.
        # This section simulates the behavior. The correct model would be 'models/tts-1' or similar.
        print("--- TTS Simulation: Generating placeholder audio file. ---")
        
        # In a real scenario with a working TTS API, you would uncomment and adapt this:
        # tts_model = genai.GenerativeModel('models/tts-1')
        # response_audio = tts_model.generate_content(full_summary, voice="...")
        # audio_data = response_audio.audio_content

        # 3. Save a placeholder audio file and yield its path
        audio_filename = f"summary_{uuid.uuid4()}.mp3"
        audio_filepath = os.path.join('static', audio_filename)
        
        # Create an empty file to simulate the audio file being created
        with open(audio_filepath, 'wb') as f:
            # When TTS is live, you'd write audio_data here: f.write(audio_data)
            pass 

        # 4. Send a special marker with the audio path to the client
        yield f"__AUDIO__:{app.static_url_path}/{audio_filename}"

    except Exception as e:
        print(f"Error during summary/TTS generation: {e}")
        yield f"__ERROR__:Sorry, an error occurred while generating the summary. Details: {str(e)}"
# ### ADD THIS NEW FUNCTION ###
def generate_follow_up_answer(question, context):
    """
    A generator function that streams an answer to a follow-up question
    based on the provided document context.
    """
    try:
        model = genai.GenerativeModel('gemini-2.5-flash')
        
        # This prompt is crucial for Retrieval-Augmented Generation (RAG)
        prompt = (
            "You are a helpful assistant. Answer the following question based ONLY on the document text provided below. "
            "If the answer is not found in the document, state that clearly. Do not use any external knowledge.\n\n"
            "--- DOCUMENT CONTEXT ---\n"
            f"{context}\n"
            "--- END OF CONTEXT ---\n\n"
            f"QUESTION: {question}"
        )
        
        stream = model.generate_content(prompt, stream=True)
        
        for chunk in stream:
            if chunk.text:
                yield chunk.text
    
    except Exception as e:
        print(f"Error during follow-up generation: {e}")
        yield f"__ERROR__:Sorry, an error occurred while generating the answer. Details: {str(e)}"
# --- Flask Routes ---
@app.route('/')
def index():
    """Renders the main HTML page."""
    return render_template('index.html')

# ### REPLACE the old /summarize-document route with this one ###
@app.route('/summarize-document', methods=['POST'])
def summarize_document():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    text_to_summarize = extract_text_from_file(file)
    if text_to_summarize is None:
        return jsonify({'error': 'Unsupported file type or failed to extract text'}), 400
    
    # This response will first stream the summary, then send the full text as context
    boundary = "---DOCUMENT_CONTEXT_BOUNDARY---"
    
    def combined_stream():
        for part in generate_summary_and_audio(text_to_summarize):
            yield part
        
        yield f"\n{boundary}\n"
        yield text_to_summarize

    return Response(combined_stream(), mimetype='text/plain')

if __name__ == '__main__':
    app.run(debug=True, port=5001)