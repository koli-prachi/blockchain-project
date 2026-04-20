from flask import Flask, request, jsonify
import pickle
import re
from web3 import Web3
from flask_cors import CORS
from solcx import compile_source, install_solc, set_solc_version

install_solc('0.8.0')
set_solc_version('0.8.0')

app = Flask(__name__)
CORS(app)

# Load model
model = pickle.load(open("model.pkl", "rb"))
vectorizer = pickle.load(open("vectorizer.pkl", "rb"))

# Clean function
def clean_text(text):
    text = str(text).lower()
    text = re.sub(r'[^a-zA-Z0-9 ]', ' ', text)
    text = re.sub(r'\s+', ' ', text)
    return text

# Blockchain setup (Ganache)
ganache_url = "http://127.0.0.1:7545"
web3 = Web3(Web3.HTTPProvider(ganache_url))

account = web3.eth.accounts[0]

# # 🔴 Replace with your contract details later
# contract_address = "0xd9145CCE52D386f254917e481eB44e9943F39138"
# contract_abi = [
#   {
#     "inputs": [
#       {
#         "internalType": "string",
#         "name": "_text",
#         "type": "string"
#       },
#       {
#         "internalType": "bool",
#         "name": "_isSpam",
#         "type": "bool"
#       }
#     ],
#     "name": "addRecord",
#     "outputs": [],
#     "stateMutability": "nonpayable",
#     "type": "function"
#   },
#   {
#     "inputs": [],
#     "name": "getCount",
#     "outputs": [
#       {
#         "internalType": "uint256",
#         "name": "",
#         "type": "uint256"
#       }
#     ],
#     "stateMutability": "view",
#     "type": "function"
#   },
#   {
#     "inputs": [
#       {
#         "internalType": "uint256",
#         "name": "index",
#         "type": "uint256"
#       }
#     ],
#     "name": "getRecord",
#     "outputs": [
#       {
#         "internalType": "string",
#         "name": "",
#         "type": "string"
#       },
#       {
#         "internalType": "bool",
#         "name": "",
#         "type": "bool"
#       }
#     ],
#     "stateMutability": "view",
#     "type": "function"
#   },
#   {
#     "inputs": [
#       {
#         "internalType": "uint256",
#         "name": "",
#         "type": "uint256"
#       }
#     ],
#     "name": "records",
#     "outputs": [
#       {
#         "internalType": "string",
#         "name": "emailText",
#         "type": "string"
#       },
#       {
#         "internalType": "bool",
#         "name": "isSpam",
#         "type": "bool"
#       }
#     ],
#     "stateMutability": "view",
#     "type": "function"
#   }
# ] # paste ABI here

# contract = web3.eth.contract(address=contract_address, abi=contract_abi)

contract_source_code = '''
pragma solidity ^0.8.0;

contract FraudDetection {
    struct EmailRecord {
        string emailText;
        bool isSpam;
    }

    EmailRecord[] public records;

    function addRecord(string memory _text, bool _isSpam) public {
        records.push(EmailRecord(_text, _isSpam));
    }

    function getCount() public view returns (uint) {
        return records.length;
    }

    function getRecord(uint index) public view returns (string memory, bool) {
        EmailRecord memory rec = records[index];
        return (rec.emailText, rec.isSpam);
    }
}
'''

compiled_sol = compile_source(contract_source_code)
contract_interface = compiled_sol['<stdin>:FraudDetection']

contract = web3.eth.contract(
    abi=contract_interface['abi'],
    bytecode=contract_interface['bin']
)

tx_hash = contract.constructor().transact({'from': account})
tx_receipt = web3.eth.wait_for_transaction_receipt(tx_hash)

contract = web3.eth.contract(
    address=tx_receipt.contractAddress,
    abi=contract_interface['abi']
)

print("✅ Contract deployed at:", tx_receipt.contractAddress)

# Prediction API
@app.route('/check', methods=['POST'])
def check_email():
    data = request.get_json()
    email = data['text']

    email_clean = clean_text(email)
    email_vec = vectorizer.transform([email_clean])

    prob = model.predict_proba(email_vec)[0][1]

    if prob > 0.3:
        result = True  # spam
    else:
        result = False

    # Send to blockchain
    tx = contract.functions.addRecord(
        email_clean,
        result
    ).transact({'from': account})

    return jsonify({
        "spam": result,
        "probability": float(prob),
        "tx_hash": str(tx.hex())
    })


@app.route('/history', methods=['GET'])
def get_history():
    count = contract.functions.getCount().call()
    
    records = []
    for i in range(count):
        rec = contract.functions.getRecord(i).call()
        records.append({
            "text": rec[0],
            "spam": rec[1]
        })
    
    return jsonify(records)
  
@app.route('/count', methods=['GET'])
def get_count():
    count = contract.functions.getCount().call()
    return {"count": count}

if __name__ == '__main__':
    app.run(debug=True, port=5000)