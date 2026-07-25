import json
import subprocess
from pathlib import Path

def run_grpcurl(port, service_method, payload_dict=None):
    """
    Executes grpcurl and returns parsed JSON or throws Exception on error.
    """
    root = Path(__file__).resolve().parent.parent.parent.parent.parent
    proto_dir = root / "opentelemetry-demo/pb"
    
    cmd = [
        "grpcurl",
        "-import-path", str(proto_dir),
        "-proto", "demo.proto",
        "-plaintext"
    ]
    if payload_dict is not None:
        cmd += ["-d", json.dumps(payload_dict)]
    else:
        cmd += ["-d", "{}"]
        
    cmd += [f"localhost:{port}", service_method]
    
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if res.returncode != 0:
            raise RuntimeError(f"grpcurl call failed: {res.stderr.strip()}")
        return json.loads(res.stdout.strip()) if res.stdout.strip() else {}
    except Exception as e:
        raise RuntimeError(f"Failed to execute grpcurl to {service_method}: {e}")

def verify_ad_service():
    """
    Oracles S01 - GetAds.
    """
    # Invoke oteldemo.AdService/GetAds
    payload = {"contextKeys": ["telescopes"]}
    res = run_grpcurl(9099, "oteldemo.AdService/GetAds", payload)
    
    ads = res.get("ads", [])
    if not ads:
        raise AssertionError("AdService returned zero advertisements!")
        
    for idx, ad in enumerate(ads):
        text = ad.get("text", "").strip()
        redirect_url = ad.get("redirectUrl", "").strip()
        if not text:
            raise AssertionError(f"Advertisement at index {idx} has an empty description text!")
        if not redirect_url:
            raise AssertionError(f"Advertisement at index {idx} has an empty redirect URL!")
            
    print("[SUCCESS] Ad gRPC Oracle validated successfully.")
    return True

def verify_payment_service():
    """
    Oracles S02 - Charge.
    """
    # Invoke oteldemo.PaymentService/Charge
    payload = {
        "amount": {
            "currencyCode": "USD",
            "units": 100,
            "nanos": 0
        },
        "creditCard": {
            "creditCardNumber": "4111111111111111",
            "creditCardCvv": 123,
            "creditCardExpirationYear": 2028,
            "creditCardExpirationMonth": 12
        }
    }
    res = run_grpcurl(50051, "oteldemo.PaymentService/Charge", payload)
    
    tx_id = res.get("transactionId", "").strip()
    if not tx_id:
        raise AssertionError("PaymentService charge response is missing or has an empty transaction ID!")
        
    print("[SUCCESS] Payment gRPC Oracle validated successfully.")
    return True

def verify_recommendation_service():
    """
    Oracles S03 - ListRecommendations.
    """
    # Invoke oteldemo.RecommendationService/ListRecommendations
    payload = {
        "productIds": ["OL39M5A9C1"]
    }
    res = run_grpcurl(8085, "oteldemo.RecommendationService/ListRecommendations", payload)
    
    product_ids = res.get("productIds", [])
    if not (1 <= len(product_ids) <= 5):
        raise AssertionError(f"RecommendationService returned invalid product count: {len(product_ids)} (expected 1 to 5)!")
        
    for idx, pid in enumerate(product_ids):
        if not pid.strip():
            raise AssertionError(f"Recommendation product ID at index {idx} is empty!")
            
    print("[SUCCESS] Recommendation gRPC Oracle validated successfully.")
    return True
