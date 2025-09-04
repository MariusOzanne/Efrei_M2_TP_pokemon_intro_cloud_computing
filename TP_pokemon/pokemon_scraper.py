import requests
from bs4 import BeautifulSoup
import boto3
from botocore.exceptions import NoCredentialsError, ClientError
import os
from urllib.parse import urljoin
import re
import tempfile

def setup_s3_client():
    """Setup S3 client - uses IAM role or AWS credentials"""
    try:
        s3 = boto3.client('s3')
        # Test connection
        s3.list_buckets()
        return s3
    except NoCredentialsError:
        print("❌ AWS credentials not found!")
        print("💡 Make sure your EC2 has an IAM role with S3 permissions")
        print("   Or run: aws configure")
        return None
    except Exception as e:
        print(f"❌ S3 connection failed: {e}")
        return None

def upload_to_s3(s3_client, file_path, bucket_name, s3_key):
    """Upload file to S3"""
    try:
        s3_client.upload_file(file_path, bucket_name, s3_key)
        return True
    except ClientError as e:
        print(f"❌ S3 upload failed for {s3_key}: {e}")
        return False

def scrape_and_upload_pokemon():
    """Scrape Pokemon images and upload to S3 in organized folders"""
    
    # Configuration
    bucket_name = "poke-image-storage" 
    if not bucket_name:
        print("❌ Bucket name required!")
        return
    
    # Setup S3
    s3 = setup_s3_client()
    if not s3:
        return
    
    # Test bucket access
    try:
        s3.head_bucket(Bucket=bucket_name)
        print(f"✅ Connected to S3 bucket: {bucket_name}")
    except ClientError:
        print(f"❌ Cannot access bucket '{bucket_name}'. Check permissions and bucket name.")
        return
    
    # Target URL
    url = "https://bulbapedia.bulbagarden.net/wiki/List_of_Pok%C3%A9mon_by_National_Pok%C3%A9dex_number"
    
    print("🎮 Fetching Pokemon page...")
    
    # Get the page
    headers = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'}
    response = requests.get(url, headers=headers)
    soup = BeautifulSoup(response.content, 'html.parser')
    
    # Find all images that look like Pokemon sprites
    images = soup.find_all('img', src=re.compile(r'.*\d+.*\.(png|jpg|gif)', re.I))
    
    print(f"📸 Found {len(images)} potential Pokemon images")
    
    downloaded = 0
    current_folder = 1
    
    for i, img in enumerate(images):
        src = img.get('src')
        
        # Skip tiny images and icons
        if any(skip in src for skip in ['16px', '20px', 'MS_', 'icon']):
            continue
            
        # Fix URL if needed
        if src.startswith('//'):
            src = 'https:' + src
        elif src.startswith('/'):
            src = urljoin("https://bulbapedia.bulbagarden.net", src)
        
        try:
            # Get filename from URL
            filename = src.split('/')[-1]
            if not filename.lower().endswith(('.png', '.jpg', '.gif')):
                filename += '.png'
            
            # Calculate folder number (folders of 100)
            folder_num = ((downloaded // 100) + 1)
            s3_key = f"pokemon_images/folder_{folder_num:02d}/{downloaded+1:03d}_{filename}"
            
            # Download image to temporary file
            img_response = requests.get(src, headers=headers, timeout=10)
            img_response.raise_for_status()
            
            # Use temporary file for upload
            with tempfile.NamedTemporaryFile(delete=False) as tmp_file:
                tmp_file.write(img_response.content)
                tmp_path = tmp_file.name
            
            # Upload to S3
            if upload_to_s3(s3, tmp_path, bucket_name, s3_key):
                downloaded += 1
                print(f"✅ Uploaded to S3: {s3_key}")
            else:
                print(f"❌ Failed to upload: {s3_key}")
            
            # Clean up temp file
            os.unlink(tmp_path)
                
        except Exception as e:
            print(f"❌ Failed to process {src}: {e}")
            continue
    
    print(f"\n🎉 Done! Uploaded {downloaded} Pokemon images to S3 bucket '{bucket_name}'")
    print(f"📁 Images organized in {((downloaded-1)//10)+1} folders of 10 images each")
    print(f"🔗 Check your S3 bucket at: https://s3.console.aws.amazon.com/s3/buckets/{bucket_name}")

if __name__ == "__main__":
    scrape_and_upload_pokemon()