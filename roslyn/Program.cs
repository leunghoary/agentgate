using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

record Change(string path, string before, string after, bool infrastructure=false);
record Finding(string path, int line, string level, string rule, string message, string advice);
class Program
{
 static readonly string[] GlobalWords={"ReplaceDbContext","AddScoped","AddTransient","AddSingleton","Configure<","UseMiddleware","UseAuthentication","UseAuthorization","AddAuthentication","AddAuthorization","ConfigureConventions","ConfigureServices","OnModelCreating","UseNpgsql","UseSqlServer"};
 static void Main(){try {
 if (OperatingSystem.IsWindows()) Console.InputEncoding = new System.Text.UTF8Encoding(false);
 var input=JsonSerializer.Deserialize<List<Change>>(Console.In.ReadToEnd(),new JsonSerializerOptions{PropertyNameCaseInsensitive=true})??new(); var all=new List<Finding>(); foreach(var c in input) all.AddRange(Analyze(c)); Console.Write(JsonSerializer.Serialize(all));}catch(Exception) {Console.Write(JsonSerializer.Serialize(new[]{new Finding("",1,"M","analysis.incomplete","Roslyn 分析异常","修复分析器错误后重试；当前检查不可视为通过")}));}}
 static IEnumerable<Finding> Analyze(Change c){
 var b=CSharpSyntaxTree.ParseText(c.before); var a=CSharpSyntaxTree.ParseText(c.after); var outp=new List<Finding>();
 if(b.GetDiagnostics().Any(x=>x.Severity==DiagnosticSeverity.Error)||a.GetDiagnostics().Any(x=>x.Severity==DiagnosticSeverity.Error)){outp.Add(new(c.path,1,"M","analysis.incomplete","C# 语法解析不完整，无法可靠比较变更","补充完整源码后重新分析"));return outp;}



 var beforeCalls=Calls(b); var afterCalls=Calls(a);
 var beforeKeys=beforeCalls.GroupBy(x=>x.Key).ToDictionary(g=>g.Key,g=>g.Count());
 var afterKeys=afterCalls.GroupBy(x=>x.Key).ToDictionary(g=>g.Key,g=>g.Count());
 if(c.infrastructure) foreach(var group in beforeCalls.GroupBy(x=>x.Key).Where(g=>IsGlobal(g.First().Name)))
 {
   var delta=group.Count()-(afterKeys.TryGetValue(group.Key,out var count)?count:0);
   for(var i=0;i<delta;i++){var x=group.ElementAt(i);outp.Add(F(c,x.Node,"H","dotnet.global_behavior","删除全局配置/注册 "+x.Name+"（"+ArgumentSummary(x.Node)+"）","检查所有共用调用方与全量回归；确认是否为有意变更"));}
 }
 if(c.infrastructure) foreach(var group in afterCalls.GroupBy(x=>x.Key).Where(g=>IsGlobal(g.First().Name)))
 {
   var delta=group.Count()-(beforeKeys.TryGetValue(group.Key,out var count)?count:0);
   for(var i=0;i<delta;i++){var x=group.ElementAt(i);outp.Add(F(c,x.Node,"H","dotnet.global_behavior","新增或恢复全局配置/注册 "+x.Name+"（"+ArgumentSummary(x.Node)+"）","确认影响范围并覆盖共用调用方回归；此提示不判断缺陷"));}
 }
 var testPath=c.path.Contains("Test",StringComparison.OrdinalIgnoreCase)||c.path.Contains("Spec",StringComparison.OrdinalIgnoreCase)||c.path.Contains("/test/",StringComparison.OrdinalIgnoreCase)||c.path.StartsWith("test/",StringComparison.OrdinalIgnoreCase);
 if(testPath){
   var beforeAssertionKeys=beforeCalls.Where(x=>IsAssertion(x.Node)).GroupBy(x=>x.Key).ToDictionary(g=>g.Key,g=>g.Count());
   var afterAssertionKeys=afterCalls.Where(x=>IsAssertion(x.Node)).GroupBy(x=>x.Key).ToDictionary(g=>g.Key,g=>g.Count());
   foreach(var group in beforeCalls.Where(x=>IsAssertion(x.Node)).GroupBy(x=>x.Key)){
     var delta=group.Count()-(afterAssertionKeys.TryGetValue(group.Key,out var count)?count:0);
     for(var i=0;i<delta;i++){var x=group.ElementAt(i);outp.Add(F(c,x.Node,"M","dotnet.test.assertion","删除断言 "+x.Name,"确认测试仍验证关键行为"));}
   }
   var beforeTests=TestMethods(b); var afterTests=TestMethods(a);
   var afterTestKeys=afterTests.GroupBy(x=>TestKey(x)).ToDictionary(g=>g.Key,g=>g.Count());
   foreach(var group in beforeTests.GroupBy(x=>TestKey(x))){
     var remaining=afterTestKeys.TryGetValue(group.Key,out var n)?n:0;
     if(remaining<group.Count()) for(var i=0;i<group.Count()-remaining;i++) outp.Add(F(c,group.ElementAt(i),"M","dotnet.test.removed","删除测试方法 "+group.ElementAt(i).Identifier,"确认该覆盖不应随需求被移除"));
   }
   var beforeSkip=SkipAttributes(b).GroupBy(x=>Tokens(x)).ToDictionary(g=>g.Key,g=>g.Count());
   var afterSkip=SkipAttributes(a).GroupBy(x=>Tokens(x)).ToDictionary(g=>g.Key,g=>g.Count());
   foreach(var group in afterSkip){ if(group.Value>(beforeSkip.TryGetValue(group.Key,out var n)?n:0)){var attr=SkipAttributes(a).First(x=>Tokens(x)==group.Key);outp.Add(F(c,attr,"M","dotnet.test.skipped","测试新增 Skip/Ignore 跳过标记","确认不是通过跳过回归测试来绕开失败"));}}
   foreach(var group in afterCalls.Where(x=>IsAssertion(x.Node)).GroupBy(x=>x.Key)){
     foreach(var call in group.Skip(beforeAssertionKeys.GetValueOrDefault(group.Key))){
       var n=(InvocationExpressionSyntax)call.Node;
       var arg=n.ArgumentList.Arguments.FirstOrDefault()?.Expression;
       if((call.Name=="True" && arg?.IsKind(SyntaxKind.TrueLiteralExpression)==true) ||
          (call.Name=="False" && arg?.IsKind(SyntaxKind.FalseLiteralExpression)==true))
         outp.Add(F(c,n,"M","dotnet.test.constant","新增恒真断言 Assert."+call.Name,"替换为能验证实际业务行为的断言"));
     }
   }
 }
 return outp.DistinctBy(x=>(x.line,x.rule,x.message));
 }
 record Call(string Key, string Name, SyntaxNode Node);
 static bool IsAssertion(SyntaxNode n)=>n is InvocationExpressionSyntax i&&(i.Expression.ToString().StartsWith("Assert.",StringComparison.Ordinal)||i.Expression.ToString().StartsWith("Should.",StringComparison.Ordinal));
 static IEnumerable<MethodDeclarationSyntax> TestMethods(SyntaxTree t)=>t.GetRoot().DescendantNodes().OfType<MethodDeclarationSyntax>().Where(m=>m.AttributeLists.SelectMany(x=>x.Attributes).Any(a=>a.Name.ToString().Split('.').Last() is "Fact" or "Theory" or "Test" or "TestMethod"));
 static string TestKey(MethodDeclarationSyntax m)=>m.Identifier+"("+string.Join(",",m.ParameterList.Parameters.Select(p=>p.Type?.WithoutTrivia().ToFullString()))+")";
 static IEnumerable<AttributeSyntax> SkipAttributes(SyntaxTree t)=>t.GetRoot().DescendantNodes().OfType<AttributeSyntax>().Where(a=>a.Name.ToString().Split('.').Last() is "Ignore" or "IgnoreAttribute" || (a.ArgumentList?.Arguments.Any(x=>x.NameEquals?.Name.Identifier.ValueText is "Skip" or "Ignore")??false));
 static string Tokens(SyntaxNode n)=>string.Join(" ",n.DescendantTokens().Select(t=>t.Text));
 static string MethodName(InvocationExpressionSyntax call){
   SimpleNameSyntax? name=call.Expression switch {
     MemberAccessExpressionSyntax m=>m.Name,MemberBindingExpressionSyntax b=>b.Name,
     SimpleNameSyntax x=>x,_=>null};
   return name==null ? "" : string.Concat(name.DescendantTokens().Select(t=>t.Text));
 }
 static List<Call> Calls(SyntaxTree t)=>t.GetRoot().DescendantNodes().OfType<InvocationExpressionSyntax>()
  .Select(n=>new Call((n.Ancestors().OfType<MethodDeclarationSyntax>().FirstOrDefault()?.Identifier.ValueText??"")+":"+Tokens(n),MethodName(n),n)).ToList();
 static string ArgumentSummary(SyntaxNode n)=>n is InvocationExpressionSyntax i?string.Join(",",i.ArgumentList.Arguments.Select(a=>a.Expression is TypeOfExpressionSyntax t?"typeof("+string.Concat(t.Type.DescendantTokens().Select(x=>x.Text))+")":"参数已隐藏")):"";
 static bool IsGlobal(string s){
   var name=s.Trim();
   return GlobalWords.Any(w=>name.StartsWith(w,StringComparison.Ordinal));
 }
 static string Name(string s){var i=s.IndexOf('(');return (i<0?s:s[..i]).Trim().Split('.').Last();}
 static Finding F(Change c,SyntaxNode n,string lev,string rule,string msg,string adv)=>new(c.path,(n.SyntaxTree==null?1:n.GetLocation().GetLineSpan().StartLinePosition.Line+1),lev,rule,msg,adv);
}
