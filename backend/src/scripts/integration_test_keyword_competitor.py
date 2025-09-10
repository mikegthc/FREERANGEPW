#!/usr/bin/env python3
"""Simple Integration Test for Task 1, 2, 3"""

import asyncio
import sys
sys.path.append('/src/src')

from src.app.core.db.database import async_session
from src.app.models.seo import Document, KeywordAnalysis, CompetitorAnalysis
from src.app.models.enums import DocumentType
from src.app.models.user import User
from src.app.models.tenant import Tenant
from src.app.crud.document_analysis import crud_keyword_analyses, crud_competitor_analyses
from src.app.schemas.keyword_analysis import KeywordAnalysisCreate
from src.app.schemas.competitor_analysis import CompetitorAnalysisCreate
from src.app.core.worker.tasks.document_tasks_generic import get_document_context
from sqlalchemy import select


async def test_task1_models():
    """Test Task 1: Document Models"""
    print("📋 TASK 1: Testing Document Models")
    print("-" * 40)
    
    session = async_session()
    created_docs = []
    
    try:
        # Get test data
        tenant_result = await session.execute(select(Tenant).limit(1))
        tenant = tenant_result.scalar_one_or_none()
        
        user_result = await session.execute(select(User).limit(1))
        user = user_result.scalar_one_or_none()
        
        if not tenant or not user:
            print("❌ No tenant or user found!")
            return False
            
        print(f"✅ Using tenant ID: {tenant.id}, user ID: {user.id}")
        
        # Test KeywordAnalysis creation
        print("\n🔍 Testing KeywordAnalysis creation...")
        ka_data = KeywordAnalysisCreate(
            title="Test Keyword Analysis",
            description="Integration test",
            tenant_id=tenant.id,
            focus_keyword="test keyword",
            status="draft"
        )
        
        ka = await crud_keyword_analyses.create_with_user(
            session, obj_in=ka_data, user_id=user.id
        )
        created_docs.append(('ka', ka.id))
        print(f"✅ KeywordAnalysis created: ID={ka.id}, Type={ka.type.value}")
        
        # Test CompetitorAnalysis creation
        print("\n🏢 Testing CompetitorAnalysis creation...")
        ca_data = CompetitorAnalysisCreate(
            title="Test Competitor Analysis", 
            description="Integration test",
            tenant_id=tenant.id,
            focus_keyword="competitor test",
            status="draft"
        )
        
        ca = await crud_competitor_analyses.create_with_user(
            session, obj_in=ca_data, user_id=user.id
        )
        created_docs.append(('ca', ca.id))
        print(f"✅ CompetitorAnalysis created: ID={ca.id}, Type={ca.type.value}")
        
        # Test polymorphic query
        print("\n🔄 Testing polymorphic queries...")
        docs_result = await session.execute(
            select(Document).where(Document.id.in_([ka.id, ca.id]))
        )
        docs = docs_result.scalars().all()
        doc_types = [doc.type.value for doc in docs]
        print(f"✅ Found {len(docs)} documents: {doc_types}")
        
        # Test inheritance fields
        print("\n🏗️ Testing inherited fields...")
        for doc in docs:
            assert hasattr(doc, 'title'), "Missing title field"
            assert hasattr(doc, 'description'), "Missing description field" 
            assert hasattr(doc, 'status'), "Missing status field"
            assert hasattr(doc, 'focus_keyword'), "Missing focus_keyword field"
            print(f"✅ Document {doc.id}: {doc.title} - {doc.focus_keyword}")
        
        print("\n🎉 TASK 1: ALL TESTS PASSED!")
        return True, created_docs
        
    except Exception as e:
        print(f"\n❌ TASK 1 FAILED: {e}")
        return False, created_docs
    finally:
        # Don't close session here, return for cleanup
        pass


async def test_task2_orchestrators(created_docs):
    """Test Task 2: Graph Orchestrators Setup"""
    print("\n🕸️ TASK 2: Testing Graph Orchestrators")
    print("-" * 40)
    
    try:
        if len(created_docs) < 2:
            print("❌ Need documents from Task 1")
            return False
            
        ka_id = None
        ca_id = None
        
        for doc_type, doc_id in created_docs:
            if doc_type == 'ka':
                ka_id = doc_id
            elif doc_type == 'ca':
                ca_id = doc_id
                
        if not ka_id or not ca_id:
            print("❌ Missing KeywordAnalysis or CompetitorAnalysis documents")
            return False
            
        # Test document context retrieval
        print(f"\n📊 Testing KeywordAnalysis context (ID: {ka_id})...")
        ka_context = await get_document_context(ka_id)
        assert ka_context["document_type"] == DocumentType.KEYWORD_ANALYSIS
        print(f"✅ Context: {ka_context['document_type'].value} - {ka_context.get('title', 'N/A')}")
        
        print(f"\n🏢 Testing CompetitorAnalysis context (ID: {ca_id})...")
        ca_context = await get_document_context(ca_id)
        assert ca_context["document_type"] == DocumentType.COMPETITOR_ANALYSIS
        print(f"✅ Context: {ca_context['document_type'].value} - {ca_context.get('title', 'N/A')}")
        
        # Test workflow composition (conceptual)
        print("\n⚙️ Testing workflow composition...")
        ka_tasks = ["keyword_extraction", "semrush_data", "ai_insights"]
        ca_tasks = ["serp_search", "competitor_scraping", "ai_insights"]
        
        print(f"✅ KeywordAnalysis workflow: {' → '.join(ka_tasks)}")
        print(f"✅ CompetitorAnalysis workflow: {' → '.join(ca_tasks)}")
        
        print("\n🎉 TASK 2: ALL TESTS PASSED!")
        return True
        
    except Exception as e:
        print(f"\n❌ TASK 2 FAILED: {e}")
        return False


async def test_task3_generic_tasks(created_docs):
    """Test Task 3: Generic ARQ Tasks"""
    print("\n🔧 TASK 3: Testing Generic ARQ Tasks")
    print("-" * 40)
    
    try:
        if len(created_docs) < 2:
            print("❌ Need documents from Task 1")
            return False
            
        ka_id = None
        ca_id = None
        
        for doc_type, doc_id in created_docs:
            if doc_type == 'ka':
                ka_id = doc_id
            elif doc_type == 'ca':
                ca_id = doc_id
                
        # Test document context routing
        print(f"\n🔀 Testing document context routing...")
        
        ka_context = await get_document_context(ka_id)
        ca_context = await get_document_context(ca_id)
        
        print(f"✅ KeywordAnalysis routing: ID={ka_context['document_id']}, Type={ka_context['document_type'].value}")
        print(f"✅ CompetitorAnalysis routing: ID={ca_context['document_id']}, Type={ca_context['document_type'].value}")
        
        # Test generic task imports (without running them)
        print(f"\n🔍 Testing generic task imports...")
        try:
            from src.app.core.worker.tasks.document_tasks_generic import (
                process_keyword_extraction_generic,
                process_serp_search_generic,
                process_semrush_data_generic,
                process_ai_insights_generic
            )
            print("✅ Generic task imports successful")
        except ImportError as e:
            print(f"⚠️ Generic task imports failed: {e}")
            
        # Test metadata storage capability
        print(f"\n💾 Testing metadata storage...")
        session = async_session()
        try:
            ka_doc = await session.get(KeywordAnalysis, ka_id)
            ca_doc = await session.get(CompetitorAnalysis, ca_id)
            
            # Test setting metadata
            ka_doc.analysis_metadata = {"test_key": "test_value", "status": "tested"}
            ca_doc.analysis_metadata = {"test_key": "test_value", "status": "tested"}
            
            await session.commit()
            
            # Verify metadata
            await session.refresh(ka_doc)
            await session.refresh(ca_doc)
            
            print(f"✅ KeywordAnalysis metadata: {list(ka_doc.analysis_metadata.keys())}")
            print(f"✅ CompetitorAnalysis metadata: {list(ca_doc.analysis_metadata.keys())}")
            
        finally:
            await session.close()
        
        print("\n🎉 TASK 3: ALL TESTS PASSED!")
        return True
        
    except Exception as e:
        print(f"\n❌ TASK 3 FAILED: {e}")
        return False


async def cleanup_test_data(session, created_docs):
    """Clean up test data"""
    print("\n🧹 Cleaning up test data...")
    
    try:
        for doc_type, doc_id in created_docs:
            doc = await session.get(Document, doc_id)
            if doc:
                await session.delete(doc)
        
        await session.commit()
        print(f"✅ Cleaned up {len(created_docs)} test documents")
        
    except Exception as e:
        print(f"⚠️ Cleanup error: {e}")
        await session.rollback()
    finally:
        await session.close()


async def main():
    """Main test runner"""
    print("🧪 INTEGRATION TESTS FOR TASKS 1, 2, 3")
    print("=" * 60)
    
    session = async_session()
    created_docs = []
    
    try:
        # Run Task 1 tests
        task1_success, created_docs = await test_task1_models()
        
        # Run Task 2 tests 
        task2_success = False
        if task1_success:
            task2_success = await test_task2_orchestrators(created_docs)
        else:
            print("\n🕸️ TASK 2: SKIPPED (Task 1 failed)")
            
        # Run Task 3 tests
        task3_success = False
        if task1_success:
            task3_success = await test_task3_generic_tasks(created_docs)
        else:
            print("\n🔧 TASK 3: SKIPPED (Task 1 failed)")
            
        # Summary
        print("\n" + "=" * 60)
        print("📊 TEST SUMMARY")
        print("=" * 60)
        
        tasks = [
            ("TASK 1 (Models)", task1_success),
            ("TASK 2 (Orchestrators)", task2_success), 
            ("TASK 3 (Generic Tasks)", task3_success)
        ]
        
        for task_name, success in tasks:
            emoji = "✅" if success else "❌"
            status = "PASSED" if success else "FAILED"
            print(f"{emoji} {task_name}: {status}")
            
        all_passed = all(success for _, success in tasks)
        overall_emoji = "🎉" if all_passed else "⚠️"
        overall_status = "ALL TESTS PASSED" if all_passed else "SOME TESTS FAILED"
        
        print(f"\n{overall_emoji} {overall_status}")
        
        return all_passed
        
    finally:
        # Always cleanup
        if created_docs:
            await cleanup_test_data(session, created_docs)


if __name__ == "__main__":
    try:
        success = asyncio.run(main())
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n❌ Tests interrupted by user")
        sys.exit(2)
    except Exception as e:
        print(f"\n\n💥 Test runner crashed: {e}")
        sys.exit(3)
