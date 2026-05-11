import os
import musicbrainzngs
import time
from pathlib import Path

# Setup MusicBrainz
musicbrainzngs.set_useragent("MusicOrganizer", "1.0", "contact@example.com")

BASE_DIR = Path("songs")

def setup_directories():
    if not BASE_DIR.exists():
        BASE_DIR.mkdir()

def sanitize_filename(name):
    """Sanitize string to be safe for filenames."""
    return "".join(c for c in name if c.isalnum() or c in (' ', '-', '_')).strip()

def get_genre(recording):
    """Extract genre/tag from recording data."""
    tags = recording.get("tag-list", [])
    if tags:
        # Return the most popular tag or the first one
        return tags[0]["name"]
    return "Unknown"

def fetch_and_organize(industry, language, year_start, year_end):
    print(f"Starting processing for {industry} ({year_start}-{year_end})...")
    
    for year in range(year_start, year_end + 1):
        print(f"  Processing Year: {year}")
        
        # Construct query
        # We search for recordings in that year with specific language
        # Note: MusicBrainz search is powerful but can be tricky. 
        # We'll try to find recordings by date and language.
        query = f"date:{year} AND language:{language}"
        
        try:
            # Limit to 10 songs per year per industry to avoid hitting rate limits and filling disk too fast for demo
            result = musicbrainzngs.search_recordings(query=query, limit=10)
            recordings = result.get("recording-list", [])
            
            for rec in recordings:
                title = rec.get("title", "Unknown Title")
                
                # Get Artist
                artist_credit = rec.get("artist-credit", [])
                if artist_credit:
                    artist_name = artist_credit[0].get("artist", {}).get("name", "Unknown Artist")
                else:
                    artist_name = "Unknown Artist"
                
                # Get Genre
                # Note: Tags are often not present in simple search results, might need detailed fetch
                # For efficiency in this demo, we'll use a placeholder or basic tag if available
                genre = get_genre(rec)
                
                # Sanitize names for paths
                safe_artist = sanitize_filename(artist_name)
                safe_genre = sanitize_filename(genre)
                safe_title = sanitize_filename(title)
                
                # Structure: songs/industry/year/artist/genre/
                # Note: User asked for: songs -> industry -> year -> artist -> genre
                
                song_dir = BASE_DIR / industry / str(year) / safe_artist / safe_genre
                song_dir.mkdir(parents=True, exist_ok=True)
                
                # Create metadata file
                file_path = song_dir / f"{safe_title}.txt"
                
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(f"Title: {title}\n")
                    f.write(f"Artist: {artist_name}\n")
                    f.write(f"Year: {year}\n")
                    f.write(f"Industry: {industry}\n")
                    f.write(f"Genre: {genre}\n")
                    f.write(f"MusicBrainz ID: {rec['id']}\n")
                
            # Be nice to the API
            time.sleep(1)
            
        except Exception as e:
            print(f"    Error fetching data for {year}: {e}")

def main():
    setup_directories()
    
    # Define industries and their approximate language filters
    # Hollywood -> English (eng)
    # Bollywood -> Hindi (hin)
    # Tollywood -> Telugu (tel)
    
    industries = [
        ("hollywood", "eng"),
        ("bollywood", "hin"),
        ("tollywood", "tel")
    ]
    
    start_year = 2002
    end_year = 2025
    
    for industry_name, lang_code in industries:
        fetch_and_organize(industry_name, lang_code, start_year, end_year)
        
    print("\nDone! Check the 'songs' folder.")

if __name__ == "__main__":
    main()
