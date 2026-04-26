#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GitHub Push Helper Script
"""

import subprocess
import sys
import io

# Set stdout to UTF-8 for Windows compatibility
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

def run_command(cmd, description):
    """Execute command and display result"""
    print(f"\n{'='*60}")
    print(f"[INFO] {description}")
    print(f"[CMD]  {cmd}")
    print('='*60)
    
    try:
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            cwd=r'd:\aicode\bian',
            encoding='utf-8',
            errors='replace'
        )
        
        print("[STDOUT]")
        if result.stdout.strip():
            print(result.stdout)
        else:
            print("(no output)")
            
        if result.stderr.strip():
            print("\n[STDERR]")
            print(result.stderr)
            
        print(f"\n[EXIT CODE] {result.returncode}")
        return result.returncode == 0
        
    except Exception as e:
        print(f"[ERROR] {e}")
        return False

def main():
    print("="*60)
    print("[GitHub Push Helper]")
    print("="*60)
    print("\nLocation: d:\\aicode\\bian")
    
    # Check Git status
    run_command("git status", "Check Git status")
    
    # View recent commits
    run_command("git log --oneline -3", "View recent commits")
    
    # Check remote config
    run_command("git remote -v", "Check remote repository")
    
    # Try fetch
    success = run_command("git fetch origin", "Fetch remote info")
    
    if not success:
        print("\n" + "="*60)
        print("[ERROR] Cannot connect to remote!")
        print("="*60)
        print("\nPossible reasons:")
        print("1. Network connection issue")
        print("2. Authentication failed (need username/password or token)")
        print("3. Insufficient permissions")
        print("\nPlease manually run:")
        print("  cd d:\\aicode\\bian")
        print("  git push origin master")
        return False
    
    # Try push
    print("\n" + "="*60)
    print("[ACTION] Pushing to GitHub...")
    print("="*60)
    
    success = run_command(
        "git push -u origin master",
        "Push code to GitHub"
    )
    
    if success:
        print("\n" + "="*60)
        print("[SUCCESS] Push completed!")
        print("="*60)
        print("\nView your code: https://github.com/hanyoujiajia/bianauto")
        return True
    else:
        print("\n" + "="*60)
        print("[FAILED] Push failed")
        print("="*60)
        print("\nManual debug commands:")
        print("  cd d:\\aicode\\bian")
        print("  git push -v origin master")
        print("\nIf authentication fails, ensure you have:")
        print("1. GitHub Personal Access Token configured")
        print("2. Or SSH Key setup")
        print("3. Or Git Credential Manager installed")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)